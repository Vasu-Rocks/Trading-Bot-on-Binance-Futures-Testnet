"""
Streamlit web front end for the Binance Futures Testnet bot.

Check-only by default: it validates orders against the live exchange rules
and shows the exact payload, without sending anything. Real Testnet orders
are enabled only when BOTH are true:
  * BINANCE_TESTNET_API_KEY / BINANCE_TESTNET_API_SECRET are set, and
  * ALLOW_LIVE_ORDERS=true
so a public deployment without keys can never place orders.

Run locally:  streamlit run app.py
"""
import os
from decimal import Decimal, ROUND_DOWN

import streamlit as st

from bot.client import has_credentials, init_client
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


def live_orders_enabled() -> bool:
    return has_credentials() and os.getenv("ALLOW_LIVE_ORDERS", "").strip().lower() == "true"


@st.cache_resource(show_spinner="Connecting to Binance Futures Testnet...")
def get_client(live: bool):
    return init_client(require_keys=live)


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


def main() -> None:
    st.set_page_config(page_title="Binance Futures Testnet Bot", page_icon="📈", layout="centered")

    live = live_orders_enabled()
    st.title("Binance Futures Testnet Bot")
    if live:
        st.warning("**Live mode:** orders are sent to the Binance Futures **Testnet** (test funds only).")
    else:
        st.info(
            "**Check-only mode:** orders are validated against Binance's live Testnet rules "
            "and the exact payload is shown, but nothing is sent. "
            "Run it locally with your Testnet keys and `ALLOW_LIVE_ORDERS=true` to place orders."
        )

    try:
        client = get_client(live)
        symbols = get_symbols(client)
    except Exception as e:  # network / geo-blocking / bad keys
        st.error(f"Could not reach Binance Futures Testnet: {e}")
        st.stop()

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
        st.stop()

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
                      help=None if live else "Disabled in check-only mode.")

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


if __name__ == "__main__":
    main()
