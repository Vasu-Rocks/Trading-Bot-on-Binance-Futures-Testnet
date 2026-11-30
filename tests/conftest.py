import os
import tempfile
from pathlib import Path

import pytest

# Keep the audit log out of the project folder while testing. Must be set
# before bot.logging_config is imported by any test module.
os.environ.setdefault(
    "TRADING_BOT_LOG_FILE", str(Path(tempfile.gettempdir()) / "trading_bot_tests.log")
)

# Plain (uncoloured) CLI output, so text assertions hold even when the
# shell forces colour or a terminal (rich honours both variables).
for _var in ("FORCE_COLOR", "TTY_COMPATIBLE"):
    os.environ.pop(_var, None)

from bot.validators import clear_exchange_info_cache  # noqa: E402


@pytest.fixture(autouse=True)
def _fresh_exchange_cache():
    """Each test sees its own mocked exchange rules, not a cached copy."""
    clear_exchange_info_cache()
    yield
    clear_exchange_info_cache()


@pytest.fixture
def mock_binance_client(mocker):
    """
    Creates a MagicMock representation of the Binance Client.
    Pre-packages common responses to prevent real network calls.
    """
    # Mock the Client class
    mock_client_class = mocker.patch("bot.client.Client")
    mock_client_instance = mock_client_class.return_value

    # Pre-program futures_ping to return {} (Success)
    mock_client_instance.futures_ping.return_value = {}

    mock_client_instance.futures_account_balance.return_value = [
        {"asset": "BNB", "balance": "1.00"},
        {"asset": "USDT", "balance": "15000.50"},
    ]
    mock_client_instance.futures_mark_price.return_value = {"symbol": "BTCUSDT", "markPrice": "60000.00"}

    # Pre-program futures_exchange_info to return a controlled dictionary
    mock_client_instance.futures_exchange_info.return_value = {
        "symbols": [
            {
                "symbol": "BTCUSDT",
                "filters": [
                    {"filterType": "PRICE_FILTER", "tickSize": "0.10"},
                    {"filterType": "LOT_SIZE", "stepSize": "0.001", "minQty": "0.001"},
                    {"filterType": "MIN_NOTIONAL", "notional": "100"},
                ],
            },
            {
                "symbol": "HALFUSDT",
                "filters": [
                    {"filterType": "PRICE_FILTER", "tickSize": "0.05"},
                    {"filterType": "LOT_SIZE", "stepSize": "5", "minQty": "5"},
                ],
            },
        ]
    }

    return mock_client_instance


@pytest.fixture
def api_keys(monkeypatch, mocker):
    """Fake credentials, and no reading of a developer's real .env file."""
    mocker.patch("bot.client.load_dotenv")
    monkeypatch.setenv("BINANCE_TESTNET_API_KEY", "test_key")
    monkeypatch.setenv("BINANCE_TESTNET_API_SECRET", "test_secret")
