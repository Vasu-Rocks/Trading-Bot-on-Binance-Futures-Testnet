from pathlib import Path

import pytest

st = pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).resolve().parent.parent / "app.py")


@pytest.fixture(autouse=True)
def _clear_streamlit_caches():
    st.cache_resource.clear()
    st.cache_data.clear()
    yield


@pytest.fixture
def web_client(mock_binance_client):
    info = mock_binance_client.futures_exchange_info.return_value
    for s in info["symbols"]:
        s.update(status="TRADING", quoteAsset="USDT", contractType="PERPETUAL")
    return mock_binance_client


@pytest.fixture
def no_keys(mocker, monkeypatch):
    mocker.patch("bot.client.load_dotenv")
    monkeypatch.delenv("BINANCE_TESTNET_API_KEY", raising=False)
    monkeypatch.delenv("BINANCE_TESTNET_API_SECRET", raising=False)
    monkeypatch.delenv("ALLOW_LIVE_ORDERS", raising=False)


def _run_app():
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception, at.exception
    return at


def _button(at, label):
    return next(b for b in at.button if b.label == label)


def test_check_only_mode_without_keys(web_client, no_keys):
    at = _run_app()
    assert "Check-only mode" in at.info[0].value
    assert _button(at, "Place order").disabled
    assert at.selectbox[0].value == "BTCUSDT"   # popular pairs listed first


def test_check_order_shows_payload_and_sends_nothing(web_client, no_keys):
    at = _run_app()
    at.selectbox[1].set_value("LIMIT").run()
    at.text_input[0].set_value("0.0129").run()   # quantity, floored to 0.012
    at.text_input[1].set_value("60000.07").run()  # limit price, floored to 60000.0
    _button(at, "Check order").click().run()

    assert not at.error
    assert "passes all checks" in at.success[0].value
    table = at.table[0].value
    assert "0.012" in table.to_string() and "60000.0" in table.to_string()
    web_client.futures_create_order.assert_not_called()


def test_typed_price_survives_mark_price_change(web_client, no_keys):
    at = _run_app()
    at.selectbox[1].set_value("LIMIT").run()
    at.text_input[1].set_value("58950.07").run()
    web_client.futures_mark_price.return_value = {"symbol": "BTCUSDT", "markPrice": "61234.5"}
    st.cache_data.clear()   # force a fresh mark price on the next rerun
    at.run()
    assert at.text_input[1].value == "58950.07"


def test_check_order_shows_validation_error(web_client, no_keys):
    at = _run_app()
    at.text_input[0].set_value("-1").run()
    _button(at, "Check order").click().run()
    assert "Quantity must be positive" in at.error[0].value


def test_keys_alone_do_not_enable_live_orders(web_client, api_keys, monkeypatch):
    monkeypatch.delenv("ALLOW_LIVE_ORDERS", raising=False)
    at = _run_app()
    assert _button(at, "Place order").disabled


def test_live_mode_places_order(web_client, api_keys, monkeypatch):
    monkeypatch.setenv("ALLOW_LIVE_ORDERS", "true")
    web_client.futures_create_order.return_value = {
        "orderId": 555, "symbol": "BTCUSDT", "side": "BUY", "type": "MARKET",
        "executedQty": "0.010", "avgPrice": "60000.0", "status": "FILLED",
    }
    at = _run_app()
    assert "Live mode" in at.warning[0].value
    _button(at, "Place order").click().run()
    web_client.futures_create_order.assert_called_once()
    assert "555" in at.table[0].value.to_string()


def test_unreachable_exchange_shows_error(web_client, no_keys):
    web_client.futures_ping.side_effect = OSError("blocked")
    at = _run_app()
    assert "Could not reach Binance" in at.error[0].value


# ---------------------------------------------------------------- Settings (keys)

def _sidebar_button(at, label):
    return next(b for b in at.sidebar.button if b.label == label)


def _enter_keys(at, key="MYAPIKEY1234567890", secret="MYSECRETVALUE99"):
    at.sidebar.text_input[0].set_value(key)
    at.sidebar.text_input[1].set_value(secret)
    _sidebar_button(at, "Use these keys").click().run()
    assert not at.exception, at.exception


def test_settings_panel_is_shown_with_masked_inputs(web_client, no_keys):
    at = _run_app()
    assert [t.label for t in at.sidebar.text_input] == ["API key", "API secret"]
    # proto type 1 == PASSWORD: the browser masks what is typed
    assert all(t.proto.type == 1 for t in at.sidebar.text_input)


def test_entering_keys_enables_placing_orders(web_client, no_keys, mocker):
    client_cls = mocker.patch("bot.client.Client", return_value=web_client)
    at = _run_app()
    assert _button(at, "Place order").disabled

    _enter_keys(at)

    client_cls.assert_called_with("MYAPIKEY1234567890", "MYSECRETVALUE99", testnet=True, ping=False)
    assert "Live mode" in at.warning[0].value and "your keys" in at.warning[0].value
    assert not _button(at, "Place order").disabled
    assert at.sidebar.metric[0].value == "15,000.50"


def test_keys_are_never_displayed(web_client, no_keys):
    at = _run_app()
    _enter_keys(at)
    shown = " ".join(
        [e.value for e in at.sidebar.caption] + [e.value for e in at.sidebar.success]
        + [e.value for e in at.sidebar.markdown] + [e.value for e in at.sidebar.metric]
    )
    assert "MYSECRETVALUE99" not in shown
    assert "MYAPIKEY1234567890" not in shown
    assert "MYAP…7890" in shown


def test_place_order_uses_the_visitors_keys(web_client, no_keys):
    web_client.futures_create_order.return_value = {
        "orderId": 777, "symbol": "BTCUSDT", "side": "BUY", "type": "MARKET",
        "executedQty": "0.010", "avgPrice": "60000.0", "status": "FILLED",
    }
    at = _run_app()
    _enter_keys(at)
    _button(at, "Place order").click().run()
    web_client.futures_create_order.assert_called_once()
    assert "777" in at.table[0].value.to_string()


def test_invalid_keys_are_rejected(web_client, no_keys):
    from binance.exceptions import BinanceAPIException

    class _Resp:
        status_code = 401
        text = '{"code": -2015, "msg": "Invalid API-key, IP, or permissions for action"}'

    web_client.futures_account_balance.side_effect = BinanceAPIException(
        _Resp(), status_code=401, text=_Resp.text
    )
    at = _run_app()
    _enter_keys(at)
    assert "Binance rejected these keys" in at.sidebar.error[0].value
    assert "MYSECRETVALUE99" not in at.sidebar.error[0].value
    assert _button(at, "Place order").disabled
    assert "Check-only mode" in at.info[0].value


def test_both_key_fields_are_required(web_client, no_keys):
    at = _run_app()
    at.sidebar.text_input[0].set_value("onlykey")
    _sidebar_button(at, "Use these keys").click().run()
    assert "Enter both" in at.sidebar.error[0].value
    assert _button(at, "Place order").disabled


def test_remove_keys_returns_to_check_only(web_client, no_keys):
    at = _run_app()
    _enter_keys(at)
    _sidebar_button(at, "Remove keys").click().run()
    assert "Check-only mode" in at.info[0].value
    assert _button(at, "Place order").disabled
    assert len(at.sidebar.text_input) == 2


def test_keys_are_not_shared_between_visitors(web_client, no_keys):
    """One visitor's keys must never enable trading for another session."""
    visitor_a = _run_app()
    _enter_keys(visitor_a)
    assert not _button(visitor_a, "Place order").disabled

    visitor_b = _run_app()   # a separate session
    assert _button(visitor_b, "Place order").disabled
    assert "Check-only mode" in visitor_b.info[0].value


def test_footer_credits_the_author(web_client, no_keys):
    at = _run_app()
    assert any("Made by **Vasu Goyal**" in c.value for c in at.caption)


def test_footer_still_shown_when_exchange_is_unreachable(web_client, no_keys):
    web_client.futures_ping.side_effect = OSError("blocked")
    at = _run_app()
    assert at.error
    assert any("Made by" in c.value for c in at.caption)
