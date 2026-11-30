import pytest

from bot.validators import (
    fetch_exchange_filters,
    format_value_to_step,
    validate_and_format_order,
)


def _validate(client, order_type, quantity, price=None, stop_price=None, symbol="BTCUSDT", side="BUY"):
    return validate_and_format_order(
        client=client,
        symbol=symbol,
        side=side,
        order_type=order_type,
        quantity=quantity,
        price=price,
        stop_price=stop_price,
    )


@pytest.mark.parametrize("value, step, expected", [
    (1.56789, "0.01", "1.56"),       # truncates, never rounds up
    (1.5, "0.001", "1.500"),         # pads to step precision
    (62500.0, "0.10", "62500.0"),    # trailing zero in step is not extra precision
    (7.3, "0.5", "7.0"),             # non power-of-ten step: floor to a multiple
    (100.07, "0.05", "100.05"),
    (23, "5", "20"),                 # integer step
    (0.00000123, "0.0000001", "0.0000012"),  # no scientific notation
])
def test_format_value_to_step(value, step, expected):
    assert format_value_to_step(value, step) == expected


def test_under_minimum_quantity(mock_binance_client):
    with pytest.raises(ValueError, match="is less than minimum required"):
        _validate(mock_binance_client, "MARKET", 0.0001)  # Below minQty of 0.001


@pytest.mark.parametrize("quantity", [0, -0.5])
def test_non_positive_quantity(mock_binance_client, quantity):
    with pytest.raises(ValueError, match="Quantity must be positive"):
        _validate(mock_binance_client, "MARKET", quantity)
    mock_binance_client.futures_exchange_info.assert_not_called()


@pytest.mark.parametrize("price", [0, -100])
def test_non_positive_price(mock_binance_client, price):
    with pytest.raises(ValueError, match="Price must be positive"):
        _validate(mock_binance_client, "LIMIT", 0.5, price=price)


def test_price_below_tick_size(mock_binance_client):
    with pytest.raises(ValueError, match="below the tick size"):
        _validate(mock_binance_client, "LIMIT", 1, price=0.01)


def test_min_notional_enforced(mock_binance_client):
    # 0.001 BTC * 50000 = 50 USDT < 100 USDT minimum
    with pytest.raises(ValueError, match="minimum notional"):
        _validate(mock_binance_client, "LIMIT", 0.001, price=50000)


def test_market_min_notional_uses_mark_price(mock_binance_client):
    # 0.001 BTC * 60000 mark = 60 USDT < 100 USDT minimum
    with pytest.raises(ValueError, match="minimum notional"):
        _validate(mock_binance_client, "MARKET", 0.001)
    mock_binance_client.futures_mark_price.assert_called_once_with(symbol="BTCUSDT")


def test_market_notional_skipped_when_mark_price_unavailable(mock_binance_client):
    mock_binance_client.futures_mark_price.side_effect = OSError("down")
    assert _validate(mock_binance_client, "MARKET", 0.001)[0] == "0.001"


def test_unknown_symbol(mock_binance_client):
    with pytest.raises(ValueError, match="invalid or not supported"):
        _validate(mock_binance_client, "MARKET", 1, symbol="NOPEUSDT")


def test_symbol_is_normalised(mock_binance_client):
    qty, _, _ = _validate(mock_binance_client, "MARKET", 0.5, symbol=" btcusdt ")
    assert qty == "0.500"


def test_non_decimal_step_symbol(mock_binance_client):
    qty, price, _ = _validate(mock_binance_client, "LIMIT", 23, price=1.27, symbol="HALFUSDT")
    assert (qty, price) == ("20", "1.25")


def test_exchange_info_is_cached(mock_binance_client):
    fetch_exchange_filters(mock_binance_client, "BTCUSDT")
    fetch_exchange_filters(mock_binance_client, "HALFUSDT")
    mock_binance_client.futures_exchange_info.assert_called_once()


def test_exchange_info_failure(mock_binance_client):
    mock_binance_client.futures_exchange_info.side_effect = OSError("down")
    with pytest.raises(ValueError, match="Failed to fetch live exchange rules"):
        _validate(mock_binance_client, "MARKET", 0.5)


@pytest.mark.parametrize("order_type, price, stop_price, quantity, expected", [
    ("MARKET", None, None, 0.5, ("0.500", None, None)),
    ("LIMIT", 62500.07, None, 0.25, ("0.250", "62500.0", None)),
    # STOP_MARKET takes its trigger via --price (or --stop-price) -> stop price
    ("STOP_MARKET", 48000, None, 0.1, ("0.100", None, "48000.0")),
    ("STOP_MARKET", None, 48000, 0.1, ("0.100", None, "48000.0")),
    ("STOP_LIMIT", 47900, 48000, 0.1, ("0.100", "47900.0", "48000.0")),
])
def test_valid_order_matrix(mock_binance_client, order_type, price, stop_price, quantity, expected):
    assert _validate(mock_binance_client, order_type, quantity, price, stop_price) == expected


@pytest.mark.parametrize("order_type, price, stop_price", [
    ("LIMIT", None, None),           # Missing price
    ("LIMIT", 50000, 49000),         # Stop price on a plain LIMIT
    ("MARKET", 50000, None),         # Market order carrying a price
    ("MARKET", None, 50000),         # Market order carrying a stop price
    ("STOP_MARKET", None, None),     # Missing trigger
    ("STOP_MARKET", 48000, 48000),   # Trigger given twice
    ("STOP_LIMIT", 48000, None),     # Missing trigger
    ("STOP_LIMIT", None, 48000),     # Missing limit price
    ("TRAILING", None, None),        # Unsupported type
])
def test_invalid_order_matrix(mock_binance_client, order_type, price, stop_price):
    with pytest.raises(ValueError):
        _validate(mock_binance_client, order_type, 0.5, price, stop_price)


def test_invalid_side(mock_binance_client):
    with pytest.raises(ValueError, match="Invalid side"):
        _validate(mock_binance_client, "MARKET", 0.5, side="HOLD")
