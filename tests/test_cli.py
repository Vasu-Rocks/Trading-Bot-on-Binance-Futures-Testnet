import pytest
from typer.testing import CliRunner

from cli import app

runner = CliRunner()


def _run(*args):
    return runner.invoke(app, list(args))


def _flat(output: str) -> str:
    """Rich wraps panel text; collapse whitespace so substring checks are stable."""
    return " ".join(output.split())


@pytest.mark.parametrize("args, message", [
    (["--type", "MARKET", "--price", "1"], "cannot be applied to a MARKET"),
    (["--type", "LIMIT"], "Price must be specified"),
    (["--type", "LIMIT", "--price", "1", "--stop-price", "1"], "Use --type STOP_LIMIT"),
    (["--type", "STOP_MARKET"], "exactly one trigger price"),
    (["--type", "STOP_LIMIT", "--price", "1"], "need both"),
    (["--type", "LIMIT", "--price", "-5"], "Price must be positive"),
])
def test_cli_fails_fast_without_network(mocker, args, message):
    init = mocker.patch("cli.init_client")
    result = _run("--symbol", "BTCUSDT", "--side", "BUY", "--quantity", "1", *args)
    assert result.exit_code == 1
    assert message in _flat(result.output)
    init.assert_not_called()


def test_cli_negative_quantity_fails_fast(mocker):
    init = mocker.patch("cli.init_client")
    result = _run("--symbol", "BTCUSDT", "--side", "BUY", "--type", "MARKET", "--quantity", "-0.5")
    assert result.exit_code == 1
    assert "Quantity must be positive" in _flat(result.output)
    init.assert_not_called()


def test_cli_market_order_receipt(mock_binance_client, api_keys):
    mock_binance_client.futures_create_order.return_value = {
        "orderId": 123456, "symbol": "BTCUSDT", "side": "BUY", "type": "MARKET",
        "executedQty": "0.500", "avgPrice": "61000.10", "price": "0", "status": "FILLED",
    }
    result = _run("--symbol", "btcusdt", "--side", "buy", "--type", "market", "--quantity", "0.5")
    assert result.exit_code == 0, result.output
    assert "Order Executed Successfully" in result.output
    assert "123456" in result.output and "FILLED" in result.output


def test_cli_stop_market_algo_receipt(mock_binance_client, api_keys):
    mock_binance_client.futures_create_order.return_value = {
        "algoId": 987, "orderType": "STOP_MARKET", "symbol": "BTCUSDT", "side": "SELL",
        "quantity": "0.100", "algoStatus": "NEW", "triggerPrice": "48000.0", "price": "0",
    }
    result = _run("--symbol", "BTCUSDT", "--side", "SELL", "--type", "STOP_MARKET",
                  "--quantity", "0.1", "--price", "48000")
    assert result.exit_code == 0, result.output
    assert "Algo" in result.output
    assert "987" in result.output and "NEW" in result.output


def test_cli_dry_run_does_not_send(mock_binance_client, api_keys):
    result = _run("--symbol", "BTCUSDT", "--side", "BUY", "--type", "LIMIT",
                  "--quantity", "0.25", "--price", "62500.07", "--dry-run")
    assert result.exit_code == 0, result.output
    assert "62500.0" in result.output and "GTC" in result.output
    mock_binance_client.futures_create_order.assert_not_called()


def test_cli_dry_run_works_without_keys(mock_binance_client, mocker, monkeypatch):
    mocker.patch("bot.client.load_dotenv")
    monkeypatch.delenv("BINANCE_TESTNET_API_KEY", raising=False)
    monkeypatch.delenv("BINANCE_TESTNET_API_SECRET", raising=False)
    result = _run("--symbol", "BTCUSDT", "--side", "BUY", "--type", "MARKET",
                  "--quantity", "0.01", "--dry-run")
    assert result.exit_code == 0, result.output
    assert "not sent" in _flat(result.output)
    mock_binance_client.futures_create_order.assert_not_called()


def test_cli_reports_exchange_rejection(mock_binance_client, api_keys):
    mock_binance_client.futures_create_order.side_effect = RuntimeError("boom")
    result = _run("--symbol", "BTCUSDT", "--side", "BUY", "--type", "MARKET", "--quantity", "0.5")
    assert result.exit_code == 1
    assert "Execution Failed" in result.output


def test_cli_missing_keys(mocker, monkeypatch):
    mocker.patch("bot.client.load_dotenv")
    monkeypatch.delenv("BINANCE_TESTNET_API_KEY", raising=False)
    monkeypatch.delenv("BINANCE_TESTNET_API_SECRET", raising=False)
    result = _run("--symbol", "BTCUSDT", "--side", "BUY", "--type", "MARKET", "--quantity", "0.5")
    assert result.exit_code == 1
    assert "API credentials not found" in _flat(result.output)
