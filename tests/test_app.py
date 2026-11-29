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
