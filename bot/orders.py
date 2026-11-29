from typing import Optional

from binance.client import Client
from binance.exceptions import BinanceAPIException

from .logging_config import logger

# CLI order type -> Binance order type. Binance calls a stop-limit order "STOP".
BINANCE_ORDER_TYPES = {
    "MARKET": "MARKET",
    "LIMIT": "LIMIT",
    "STOP_MARKET": "STOP_MARKET",
    "STOP_LIMIT": "STOP",
}


def build_order_payload(
    symbol: str,
    side: str,
    order_type: str,
    quantity: str,
    price: Optional[str] = None,
    stop_price: Optional[str] = None,
) -> dict:
    """
    Builds the futures_create_order payload. Expects values already formatted
    by validators.validate_and_format_order (exact strings).
    """
    cli_type = order_type.upper()
    if cli_type not in BINANCE_ORDER_TYPES:
        raise ValueError(f"Invalid order type: {order_type}.")

    payload = {
        "symbol": symbol.strip().upper(),
        "side": side.upper(),
        "type": BINANCE_ORDER_TYPES[cli_type],
        "quantity": quantity,
    }

    if cli_type == "MARKET":
        # Ask for the fill result so executed qty / avg price are populated.
        payload["newOrderRespType"] = "RESULT"
    elif cli_type == "LIMIT":
        payload["price"] = price
        payload["timeInForce"] = "GTC"
    elif cli_type == "STOP_MARKET":
        # Backwards compatible: the trigger may arrive as `price`.
        payload["stopPrice"] = stop_price if stop_price is not None else price
    elif cli_type == "STOP_LIMIT":
        payload["price"] = price
        payload["stopPrice"] = stop_price
        payload["timeInForce"] = "GTC"

    return payload


def normalize_order_response(response: dict) -> dict:
    """
    Maps both response shapes to one set of keys for display.

    Since 2025-12-09 Binance routes conditional orders (STOP_MARKET, STOP, ...)
    through the Algo Order API, which answers with algoId/algoStatus/triggerPrice
    instead of orderId/status/stopPrice. python-binance does the routing; this
    makes the receipt look the same either way.
    """
    is_algo = "algoId" in response
    return {
        "order_id": str(response.get("algoId") if is_algo else response.get("orderId")),
        "symbol": response.get("symbol", ""),
        "side": response.get("side", ""),
        "type": response.get("orderType") or response.get("type", ""),
        "quantity": response.get("quantity") or response.get("origQty", ""),
        "executed_qty": response.get("executedQty", "0"),
        "avg_price": response.get("avgPrice", "0"),
        "price": response.get("price", "0"),
        "stop_price": response.get("triggerPrice") or response.get("stopPrice", "0"),
        "status": response.get("algoStatus") if is_algo else response.get("status", ""),
        "is_algo": is_algo,
    }


def execute_order(
    client: Client,
    symbol: str,
    side: str,
    order_type: str,
    quantity: str,
    price: Optional[str] = None,
    stop_price: Optional[str] = None,
) -> dict:
    """
    Constructs and fires the order payload to Binance Futures Testnet.
    Expects strictly formatted string values for quantity and prices.
    Returns the raw exchange response.
    """
    payload = build_order_payload(symbol, side, order_type, quantity, price, stop_price)

    logger.info(f"Dispatching order payload: {payload}")

    try:
        response = client.futures_create_order(**payload)
        logger.info(f"Order response: {response}")
        return response
    except BinanceAPIException as e:
        logger.error(f"Binance API Rejected Order: {e.message} (Code: {e.code}) | Payload: {payload}")
        # Raise a clean exception for the CLI layer to catch
        raise RuntimeError(f"Order rejected by exchange: {e.message}") from e
    except Exception as e:
        logger.error(f"Network/System error during order execution: {e} | Payload: {payload}")
        raise RuntimeError("Failed to send order due to network or system error.") from e
