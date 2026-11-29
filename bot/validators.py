from decimal import Decimal, InvalidOperation, ROUND_DOWN
from typing import NamedTuple, Optional

from binance.client import Client

from .logging_config import logger

SIDES = ("BUY", "SELL")
ORDER_TYPES = ("MARKET", "LIMIT", "STOP_MARKET", "STOP_LIMIT")
PRICED_TYPES = ("LIMIT", "STOP_LIMIT")      # need a limit price
TRIGGERED_TYPES = ("STOP_MARKET", "STOP_LIMIT")  # need a trigger (stop) price

# Module-level cache to prevent sluggish CLI performance and rate limiting
_exchange_info_cache = None


class SymbolFilters(NamedTuple):
    tick_size: str
    step_size: str
    min_qty: str
    min_notional: Optional[str] = None


def clear_exchange_info_cache() -> None:
    """Drops the cached exchange info (used by tests and long-running callers)."""
    global _exchange_info_cache
    _exchange_info_cache = None


def fetch_exchange_filters(client: Client, symbol: str) -> SymbolFilters:
    """
    Fetches the dynamic exchange rules for a given symbol from Binance Futures.
    Returns tick size, step size, min quantity and min notional. Caches the
    exchange info response for the lifetime of the process.
    """
    global _exchange_info_cache
    if not _exchange_info_cache:
        try:
            logger.debug("Fetching futures exchange info (first time setup)...")
            _exchange_info_cache = client.futures_exchange_info()
        except Exception as e:
            logger.error(f"Failed to fetch exchange info: {e}")
            raise ValueError("Failed to fetch live exchange rules. Please check network.") from e

    for s in _exchange_info_cache.get("symbols", []):
        if s["symbol"] != symbol:
            continue

        filters = {f["filterType"]: f for f in s.get("filters", [])}
        price_filter = filters.get("PRICE_FILTER", {})
        lot_size = filters.get("LOT_SIZE", {})
        tick_size = price_filter.get("tickSize")
        step_size = lot_size.get("stepSize")
        min_qty = lot_size.get("minQty")
        min_notional = filters.get("MIN_NOTIONAL", {}).get("notional")

        if not tick_size or not step_size or not min_qty:
            logger.error(f"Missing essential filters for {symbol}. Filters: {s.get('filters')}")
            raise ValueError(f"Could not extract strict trading filters for {symbol}.")

        return SymbolFilters(tick_size, step_size, min_qty, min_notional)

    logger.error(f"Symbol {symbol} not found in exchange info.")
    raise ValueError(f"Symbol {symbol} is invalid or not supported on Futures Testnet.")


def get_mark_price(client: Client, symbol: str) -> Optional[str]:
    """Current mark price for symbol as a string, or None if it can't be read."""
    try:
        mark = str(client.futures_mark_price(symbol=symbol)["markPrice"])
        if Decimal(mark) > 0:
            return mark
    except Exception as e:  # informational only; never block the order on it
        logger.warning(f"Could not read mark price for {symbol}: {e}")
    return None


def _to_decimal(value, name: str) -> Decimal:
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError) as e:
        raise ValueError(f"{name} must be a number, got {value!r}.") from e
    if not dec.is_finite():
        raise ValueError(f"{name} must be a finite number, got {value!r}.")
    return dec


def format_value_to_step(value, step_str: str) -> str:
    """
    Floors a value to the nearest multiple of step_str and renders it with the
    step's precision, as an exact string (never scientific notation).

    Works for power-of-ten steps ("0.001") as well as other steps ("0.5", "5").
    Example: value=1.5, step_str="0.001" -> "1.500"; value=7.3, step_str="0.5" -> "7.0"
    """
    step = Decimal(step_str)
    if step <= 0:
        raise ValueError(f"Invalid step size {step_str!r}.")
    val = _to_decimal(value, "Value")

    # Floor to a multiple of the step; ROUND_DOWN never rounds up into an
    # invalid LOT_SIZE / PRICE_FILTER value.
    steps = (val / step).to_integral_value(rounding=ROUND_DOWN)
    floored = steps * step

    # Render with the step's own number of decimals (e.g. "0.10" -> 1 decimal).
    exponent = min(step.normalize().as_tuple().exponent, 0)
    floored = floored.quantize(Decimal(1).scaleb(exponent))
    return "{:f}".format(floored)


def validate_and_format_order(
    client: Client,
    symbol: str,
    side: str,
    order_type: str,
    quantity: float,
    price: Optional[float] = None,
    stop_price: Optional[float] = None,
):
    """
    Performs pre-flight checks and strictly formats values against live exchange rules.

    Price rules:
      MARKET      -> no price, no stop price
      LIMIT       -> price
      STOP_MARKET -> trigger price, passed as `price` (or `stop_price`)
      STOP_LIMIT  -> price (limit) and stop_price (trigger)

    Returns (formatted_quantity, formatted_price, formatted_stop_price); unused
    values are None. For STOP_MARKET the trigger is returned as the stop price.
    """
    symbol = symbol.strip().upper()
    side = side.upper()
    order_type = order_type.upper()

    if not symbol:
        raise ValueError("Symbol must not be empty.")

    if side not in SIDES:
        raise ValueError(f"Invalid side: {side}. Must be BUY or SELL.")

    if order_type not in ORDER_TYPES:
        raise ValueError(f"Invalid order type: {order_type}. Must be one of {', '.join(ORDER_TYPES)}.")

    # STOP_MARKET historically takes its trigger via --price; accept either.
    if order_type == "STOP_MARKET":
        if price is not None and stop_price is not None:
            raise ValueError("Give the STOP_MARKET trigger price once, via --price or --stop-price.")
        stop_price = stop_price if stop_price is not None else price
        price = None
        if stop_price is None:
            raise ValueError("A trigger price must be provided for STOP_MARKET orders.")

    if order_type == "MARKET" and (price is not None or stop_price is not None):
        raise ValueError("Price cannot be applied to a MARKET order.")

    if order_type == "LIMIT":
        if price is None:
            raise ValueError("Price must be provided for LIMIT orders.")
        if stop_price is not None:
            raise ValueError("Stop price cannot be applied to a LIMIT order. Use STOP_LIMIT.")

    if order_type == "STOP_LIMIT" and (price is None or stop_price is None):
        raise ValueError("STOP_LIMIT orders need both --price (limit) and --stop-price (trigger).")

    qty_dec = _to_decimal(quantity, "Quantity")
    if qty_dec <= 0:
        raise ValueError(f"Quantity must be positive, got {quantity}.")
    for name, value in (("Price", price), ("Stop price", stop_price)):
        if value is not None and _to_decimal(value, name) <= 0:
            raise ValueError(f"{name} must be positive, got {value}.")

    # Fetch rules
    filters = fetch_exchange_filters(client, symbol)
    logger.debug(f"[{symbol}] Filters: {filters._asdict()}")

    # Format first, then validate the value that will actually be sent.
    fmt_quantity = format_value_to_step(quantity, filters.step_size)
    if Decimal(fmt_quantity) < Decimal(filters.min_qty):
        raise ValueError(
            f"Quantity {quantity} is less than minimum required {filters.min_qty} for {symbol}."
        )

    fmt_price = format_value_to_step(price, filters.tick_size) if price is not None else None
    fmt_stop = format_value_to_step(stop_price, filters.tick_size) if stop_price is not None else None
    for name, raw, fmt in (("Price", price, fmt_price), ("Stop price", stop_price, fmt_stop)):
        if fmt is not None and Decimal(fmt) <= 0:
            raise ValueError(f"{name} {raw} is below the tick size {filters.tick_size} for {symbol}.")

    # Notional check. Priced orders use their own price; MARKET orders use the
    # current mark price (skipped if it can't be fetched; the exchange still checks).
    ref_price = fmt_price or fmt_stop
    if ref_price is None and filters.min_notional:
        ref_price = get_mark_price(client, symbol)
    if filters.min_notional and ref_price is not None:
        notional = Decimal(fmt_quantity) * Decimal(ref_price)
        if notional < Decimal(filters.min_notional):
            raise ValueError(
                f"Order value {notional.quantize(Decimal('0.01'), rounding=ROUND_DOWN):f} USDT is below the minimum notional "
                f"{filters.min_notional} for {symbol}. Increase quantity or price."
            )

    logger.debug(f"Formatted input: qty={fmt_quantity}, price={fmt_price}, stop_price={fmt_stop}")

    return fmt_quantity, fmt_price, fmt_stop
