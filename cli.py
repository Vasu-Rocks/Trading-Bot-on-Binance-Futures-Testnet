from enum import Enum
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from bot.client import init_client
from bot.orders import build_order_payload, execute_order, normalize_order_response
from bot.validators import validate_and_format_order

app = typer.Typer(help="Binance Futures Testnet Trading Bot", add_completion=False)
console = Console()


class Side(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP_MARKET = "STOP_MARKET"
    STOP_LIMIT = "STOP_LIMIT"


def _fail(message: str, title: str = "Validation Error") -> None:
    console.print(Panel(message, title=title, style="bold red"))
    raise typer.Exit(code=1)


def _print_receipt(response: dict) -> None:
    receipt = normalize_order_response(response)
    title = "Conditional (Algo) Order Accepted" if receipt["is_algo"] else "Order Executed Successfully"
    console.print(Panel(title, style="bold green"))

    table = Table(title="Order Response Details", show_header=True, header_style="bold magenta")
    table.add_column("Algo ID" if receipt["is_algo"] else "Order ID", style="cyan")
    table.add_column("Symbol", style="yellow")
    table.add_column("Side", style="blue")
    table.add_column("Type", style="green")
    if receipt["is_algo"]:
        table.add_column("Qty", justify="right")
        table.add_column("Trigger Price", justify="right")
        table.add_column("Limit Price", justify="right")
        row = (receipt["quantity"], receipt["stop_price"], receipt["price"])
    else:
        table.add_column("Exec Qty", justify="right")
        table.add_column("Avg Price", justify="right")
        table.add_column("Limit Price", justify="right")
        row = (receipt["executed_qty"], receipt["avg_price"], receipt["price"])
    table.add_column("Status", style="bold")

    table.add_row(
        receipt["order_id"],
        receipt["symbol"],
        receipt["side"],
        receipt["type"],
        *(str(v) for v in row),
        str(receipt["status"]),
    )
    console.print(table)


@app.command("order")
def place_order(
    symbol: str = typer.Option(..., help="Trading pair symbol, e.g., BTCUSDT"),
    side: Side = typer.Option(..., case_sensitive=False, help="Order side: BUY or SELL"),
    order_type: OrderType = typer.Option(
        ..., "--type", case_sensitive=False, help="Type of order: MARKET, LIMIT, STOP_MARKET, STOP_LIMIT"
    ),
    quantity: float = typer.Option(..., help="Quantity to trade (base asset)"),
    price: Optional[float] = typer.Option(
        None, help="Limit price (LIMIT, STOP_LIMIT) or trigger price (STOP_MARKET)"
    ),
    stop_price: Optional[float] = typer.Option(
        None, "--stop-price", help="Trigger price (STOP_LIMIT; optional alias for STOP_MARKET)"
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Validate against live exchange rules and show the payload without sending it (no API keys needed)"
    ),
):
    """
    Places an order on Binance Futures Testnet.
    """
    # Step 0: Cross-parameter validation (fail fast, before any network call)
    if quantity <= 0:
        _fail(f"Quantity must be positive, got {quantity}.")
    for name, value in (("Price", price), ("Stop price", stop_price)):
        if value is not None and value <= 0:
            _fail(f"{name} must be positive, got {value}.")
    if order_type == OrderType.MARKET and (price is not None or stop_price is not None):
        _fail("Price cannot be applied to a MARKET order.")
    if order_type == OrderType.LIMIT and price is None:
        _fail("Price must be specified for LIMIT orders.")
    if order_type == OrderType.LIMIT and stop_price is not None:
        _fail("Stop price cannot be applied to a LIMIT order. Use --type STOP_LIMIT.")
    if order_type == OrderType.STOP_MARKET and (price is None) == (stop_price is None):
        _fail("STOP_MARKET needs exactly one trigger price, via --price or --stop-price.")
    if order_type == OrderType.STOP_LIMIT and (price is None or stop_price is None):
        _fail("STOP_LIMIT orders need both --price (limit) and --stop-price (trigger).")

    # Extract strings from Enum objects to avoid the Enum Object Trap in the backend
    side_str = side.value
    type_str = order_type.value

    try:
        # Step A: Boot up (a dry run only reads public data, so keys are optional)
        client = init_client(require_keys=not dry_run)

        # Step B: Validate & Format
        fmt_quantity, fmt_price, fmt_stop = validate_and_format_order(
            client=client,
            symbol=symbol,
            side=side_str,
            order_type=type_str,
            quantity=quantity,
            price=price,
            stop_price=stop_price,
        )

        if dry_run:
            payload = build_order_payload(symbol, side_str, type_str, fmt_quantity, fmt_price, fmt_stop)
            table = Table(title="Dry Run - Order Payload (not sent)", show_header=True, header_style="bold magenta")
            table.add_column("Field", style="cyan")
            table.add_column("Value")
            for key, value in payload.items():
                table.add_row(key, str(value))
            console.print(table)
            return

        # Step C: Execute
        response = execute_order(
            client=client,
            symbol=symbol,
            side=side_str,
            order_type=type_str,
            quantity=fmt_quantity,
            price=fmt_price,
            stop_price=fmt_stop,
        )
        _print_receipt(response)

    except (ValueError, ConnectionError, RuntimeError) as e:
        _fail(str(e), title="Execution Failed")


if __name__ == "__main__":
    app()
