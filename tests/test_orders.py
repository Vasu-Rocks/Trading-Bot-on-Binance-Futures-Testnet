import pytest
from binance.exceptions import BinanceAPIException

from bot.orders import build_order_payload, execute_order, normalize_order_response


class _MockResponse:
    def __init__(self, status_code, text):
        self.status_code = status_code
        self.text = text


def test_execute_market_order_requests_fill_result(mock_binance_client):
    execute_order(mock_binance_client, "BTCUSDT", "BUY", "MARKET", "0.500")
    mock_binance_client.futures_create_order.assert_called_once_with(
        symbol="BTCUSDT", side="BUY", type="MARKET", quantity="0.500", newOrderRespType="RESULT"
    )


def test_execute_limit_order(mock_binance_client):
    """LIMIT orders explicitly append timeInForce="GTC"."""
    execute_order(mock_binance_client, "BTCUSDT", "SELL", "LIMIT", "0.500", price="50000.00")
    mock_binance_client.futures_create_order.assert_called_once_with(
        symbol="BTCUSDT", side="SELL", type="LIMIT", quantity="0.500",
        price="50000.00", timeInForce="GTC",
    )


@pytest.mark.parametrize("kwargs", [{"price": "48000.00"}, {"stop_price": "48000.00"}])
def test_execute_stop_market_order(mock_binance_client, kwargs):
    """STOP_MARKET maps the trigger to stopPrice, whichever argument carried it."""
    execute_order(mock_binance_client, "BTCUSDT", "SELL", "STOP_MARKET", "0.100", **kwargs)
    mock_binance_client.futures_create_order.assert_called_once_with(
        symbol="BTCUSDT", side="SELL", type="STOP_MARKET", quantity="0.100", stopPrice="48000.00"
    )


def test_execute_stop_limit_order(mock_binance_client):
    """STOP_LIMIT is Binance's STOP type: limit price + trigger + GTC."""
    execute_order(
        mock_binance_client, "BTCUSDT", "BUY", "STOP_LIMIT", "0.100",
        price="48100.0", stop_price="48000.0",
    )
    mock_binance_client.futures_create_order.assert_called_once_with(
        symbol="BTCUSDT", side="BUY", type="STOP", quantity="0.100",
        price="48100.0", stopPrice="48000.0", timeInForce="GTC",
    )


def test_build_payload_rejects_unknown_type():
    with pytest.raises(ValueError):
        build_order_payload("BTCUSDT", "BUY", "OCO", "1")


def test_execute_order_exception_sanitization(mock_binance_client):
    """Raw BinanceAPIExceptions are re-raised as clean RuntimeErrors."""
    text = '{"code": -2019, "msg": "Margin is insufficient."}'
    mock_binance_client.futures_create_order.side_effect = BinanceAPIException(
        _MockResponse(400, text), status_code=400, text=text
    )
    with pytest.raises(RuntimeError, match="Order rejected by exchange: Margin is insufficient."):
        execute_order(mock_binance_client, "BTCUSDT", "BUY", "MARKET", "0.500")


def test_execute_order_network_error(mock_binance_client):
    mock_binance_client.futures_create_order.side_effect = TimeoutError("timed out")
    with pytest.raises(RuntimeError, match="network or system error"):
        execute_order(mock_binance_client, "BTCUSDT", "BUY", "MARKET", "0.500")


def test_normalize_regular_response():
    receipt = normalize_order_response({
        "orderId": 42, "symbol": "BTCUSDT", "side": "BUY", "type": "MARKET",
        "origQty": "0.500", "executedQty": "0.500", "avgPrice": "61000.10",
        "price": "0", "status": "FILLED",
    })
    assert receipt["is_algo"] is False
    assert receipt["order_id"] == "42"
    assert receipt["status"] == "FILLED"
    assert receipt["avg_price"] == "61000.10"


def test_normalize_algo_response():
    """Conditional orders come back from the Algo Order API with different keys."""
    receipt = normalize_order_response({
        "algoId": 7, "clientAlgoId": "x", "algoType": "CONDITIONAL", "orderType": "STOP_MARKET",
        "symbol": "BTCUSDT", "side": "SELL", "quantity": "0.100",
        "algoStatus": "NEW", "triggerPrice": "48000.0", "price": "0",
    })
    assert receipt["is_algo"] is True
    assert receipt["order_id"] == "7"
    assert receipt["type"] == "STOP_MARKET"
    assert receipt["status"] == "NEW"
    assert receipt["stop_price"] == "48000.0"
