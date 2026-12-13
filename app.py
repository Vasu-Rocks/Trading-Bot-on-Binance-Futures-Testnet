"""
Streamlit web front end for the Binance Futures Testnet bot.

Check-only by default: it validates orders against the live exchange rules
and shows the exact payload, without sending anything. Real Testnet orders
are enabled in either of two ways:
  * Settings (sidebar): a visitor pastes their own Testnet API keys. They are
    verified with Binance, kept only in that visitor's browser session (server
    memory), never written to disk or logs, and gone on "Remove keys" or when
    the session ends. Nobody can use anyone else's keys.
  * Server keys: BINANCE_TESTNET_API_KEY / _API_SECRET are set AND
    ALLOW_LIVE_ORDERS=true (for running it locally from a .env file).
A public deployment with neither can never place orders.

Run locally:  streamlit run app.py
"""
import os
from decimal import Decimal, ROUND_DOWN

import streamlit as st

from bot.client import has_credentials, init_client, verify_credentials
from bot.orders import build_order_payload, execute_order, normalize_order_response
from bot.validators import (
    ORDER_TYPES,
    PRICED_TYPES,
    TRIGGERED_TYPES,
    fetch_exchange_filters,
    get_mark_price,
    validate_and_format_order,
)

POPULAR = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]
TYPE_HELP = {
    "MARKET": "Fills immediately at the best available price.",
    "LIMIT": "Rests on the order book at your price until filled or cancelled (GTC).",
    "STOP_MARKET": "Becomes a market order once the trigger price is reached.",
    "STOP_LIMIT": "Becomes a limit order at your limit price once the trigger is reached.",
}


def server_keys_enabled() -> bool:
    """Keys from the server's environment / .env, and explicitly allowed to trade."""
    return has_credentials() and os.getenv("ALLOW_LIVE_ORDERS", "").strip().lower() == "true"


@st.cache_resource(show_spinner="Connecting to Binance Futures Testnet...")
def get_shared_client(server_live: bool):
    """Shared by all visitors, so it only ever holds the server's own (or no) keys."""
    return init_client(require_keys=server_live)


def mask_key(key: str) -> str:
    return f"{key[:4]}…{key[-4:]}" if len(key) > 10 else "••••"


def render_settings() -> None:
    """Sidebar where a visitor can supply their own Testnet keys for this session."""
    with st.sidebar:
        st.header("⚙️ Settings")
        session = st.session_state.get("session_keys")

        if session:
            st.success("Your Testnet keys are active for this session.")
            st.caption(f"API key `{session['masked']}`")
            st.metric("Testnet USDT balance", f"{Decimal(session['balance']):,.2f}")
            if st.button("Remove keys", use_container_width=True):
                del st.session_state["session_keys"]
                st.rerun()
        else:
            st.caption(
                "Add your own **Binance Futures Testnet** API keys to place orders. "
                "Create them at [testnet.binancefuture.com](https://testnet.binancefuture.com) "
                "(API Key tab)."
            )
            # clear_on_submit wipes the typed values from the widgets after submitting.
            with st.form("api_keys", clear_on_submit=True, border=False):
                api_key = st.text_input("API key", type="password")
                api_secret = st.text_input("API secret", type="password")
                submitted = st.form_submit_button("Use these keys", use_container_width=True)
            if submitted:
                api_key, api_secret = api_key.strip(), api_secret.strip()
                if not api_key or not api_secret:
                    st.error("Enter both the API key and the API secret.")
                else:
                    try:
                        client = init_client(api_key=api_key, api_secret=api_secret)
                        balance = verify_credentials(client)
                    except (ValueError, ConnectionError) as e:
                        st.error(str(e))
                    else:
                        # Only the client (which holds the secret in memory) is kept;
                        # this lives in this visitor's session and is never cached or shared.
                        st.session_state["session_keys"] = {
                            "client": client, "masked": mask_key(api_key), "balance": balance,
                        }
                        st.rerun()

        st.divider()
        st.caption(
            "🔒 Testnet keys only, never your real Binance keys. Keys stay in memory for this "
            "browser session: they are never saved, logged or shared, and they are dropped when "
            "you click **Remove keys** or close the tab."
        )


def current_mode() -> str:
    """'session' (visitor's own keys), 'server' (server env keys) or 'check' (no orders)."""
    if st.session_state.get("session_keys"):
        return "session"
    return "server" if server_keys_enabled() else "check"


def current_client():
    session = st.session_state.get("session_keys")
    return session["client"] if session else get_shared_client(server_keys_enabled())


@st.cache_data(ttl=3600, show_spinner=False)
def get_symbols(_client) -> list[str]:
    info = _client.futures_exchange_info()
    symbols = sorted(
        s["symbol"]
        for s in info.get("symbols", [])
        if s.get("status") == "TRADING" and s.get("quoteAsset") == "USDT"
        and s.get("contractType") == "PERPETUAL"
    )
    # Popular pairs first, then the rest alphabetically.
    return [s for s in POPULAR if s in symbols] + [s for s in symbols if s not in POPULAR]


@st.cache_data(ttl=10, show_spinner=False)
def get_cached_mark_price(_client, symbol: str):
    return get_mark_price(_client, symbol)


def _blank_to_none(text: str):
    text = (text or "").strip()
    return text or None


def run_page() -> None:
    st.set_page_config(
        page_title="Binance Futures Testnet Bot", page_icon="📈", layout="centered",
        initial_sidebar_state="expanded",
    )

    render_settings()
    mode = current_mode()
    live = mode != "check"
    st.title("Binance Futures Testnet Bot")
    if mode == "session":
        st.warning("**Live mode:** orders are sent to the Binance Futures **Testnet** with your keys (test funds only).")
    elif mode == "server":
        st.warning("**Live mode:** orders are sent to the Binance Futures **Testnet** (test funds only).")
    else:
        st.info(
            "**Check-only mode:** orders are validated against Binance's live Testnet rules "
            "and the exact payload is shown, but nothing is sent. "
            "Add your Testnet API keys in **Settings** (sidebar) to place orders."
        )

    try:
        client = current_client()
        symbols = get_symbols(client)
    except Exception as e:  # network / geo-blocking / bad keys
        st.error(f"Could not reach Binance Futures Testnet: {e}")
        halt()

    col1, col2 = st.columns(2)
    symbol = col1.selectbox("Symbol", symbols, index=0)
    side = col2.radio("Side", ["BUY", "SELL"], horizontal=True)
    order_type = st.selectbox("Order type", ORDER_TYPES, help="\n\n".join(f"**{k}**: {v}" for k, v in TYPE_HELP.items()))
    st.caption(TYPE_HELP[order_type])

    # Exchange rules and current price for the chosen symbol
    try:
        filters = fetch_exchange_filters(client, symbol)
        mark = get_cached_mark_price(client, symbol)
    except ValueError as e:
        st.error(str(e))
        halt()

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Mark price", f"{Decimal(mark):,.2f}" if mark else "n/a")
    m2.metric("Min qty", filters.min_qty)
    m3.metric("Qty step", filters.step_size)
    m4.metric("Min value", f"{filters.min_notional} USDT" if filters.min_notional else "n/a")

    # Pre-fill prices with the mark price once per symbol. Widgets are keyed and
    # get no `value=`, so a changing mark price never wipes what the user typed.
    if st.session_state.get("prefilled_for") != symbol:
        default = str(Decimal(mark).quantize(Decimal("1"))) if mark else ""
        st.session_state.update(limit_price=default, trigger_price=default, prefilled_for=symbol)
    st.session_state.setdefault("quantity", "0.01")

    quantity = st.text_input("Quantity", key="quantity", help=f"Floored to a multiple of {filters.step_size}.")
    price = stop_price = None
    c1, c2 = st.columns(2)
    if order_type in PRICED_TYPES:
        price = c1.text_input("Limit price (USDT)", key="limit_price")
    if order_type in TRIGGERED_TYPES:
        stop_price = c2.text_input("Trigger price (USDT)", key="trigger_price")

    b1, b2 = st.columns(2)
    check = b1.button("Check order", use_container_width=True)
    place = b2.button("Place order", type="primary", use_container_width=True, disabled=not live,
                      help=None if live else "Disabled in check-only mode. Add your Testnet keys in Settings.")

    if not (check or place):
        return

    try:
        fmt_qty, fmt_price, fmt_stop = validate_and_format_order(
            client=client, symbol=symbol, side=side, order_type=order_type,
            quantity=_blank_to_none(quantity) or "", price=_blank_to_none(price),
            stop_price=_blank_to_none(stop_price),
        )
    except ValueError as e:
        st.error(f"**Rejected before sending:** {e}")
        return

    ref = fmt_price or fmt_stop or mark
    if ref:
        value = (Decimal(fmt_qty) * Decimal(ref)).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
        st.success(f"Order passes all checks. Estimated value: **{value:,} USDT**")
    else:
        st.success("Order passes all checks.")

    payload = build_order_payload(symbol, side, order_type, fmt_qty, fmt_price, fmt_stop)

    if check:
        st.subheader("Payload (not sent)")
        st.table({"Field": list(payload), "Value": [str(v) for v in payload.values()]})
        return

    try:
        response = execute_order(client, symbol, side, order_type, fmt_qty, fmt_price, fmt_stop)
    except RuntimeError as e:
        st.error(str(e))
        return

    receipt = normalize_order_response(response)
    st.subheader("Conditional (algo) order accepted" if receipt["is_algo"] else "Order placed")
    st.table({k.replace("_", " ").title(): [str(v)] for k, v in receipt.items() if k != "is_algo"})


class _Halt(Exception):
    """Ends the page early, like st.stop(), but lets the footer still render."""


def halt() -> None:
    raise _Halt()


AUTHOR = "Vasu Goyal"
AUTHOR_URL = "https://github.com/Vasu-Rocks"
REPO_URL = "https://github.com/Vasu-Rocks/Trading-Bot-on-Binance-Futures-Testnet"


def render_footer() -> None:
    st.divider()
    st.caption(
        f"Made by **{AUTHOR}** · [GitHub]({AUTHOR_URL}) · [Source code]({REPO_URL}) · "
        "Binance Futures **Testnet** only, no real funds."
    )


def main() -> None:
    try:
        run_page()
    except _Halt:
        pass
    finally:
        # Always shown, even when the page stops early (st.stop / validation errors).
        render_footer()


if __name__ == "__main__":
    main()
