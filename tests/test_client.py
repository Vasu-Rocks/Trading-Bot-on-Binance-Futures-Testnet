import pytest
from binance.exceptions import BinanceAPIException

from bot.client import init_client


class _MockResponse:
    status_code = 401
    text = '{"code": -2015, "msg": "Invalid API-key, IP, or permissions"}'


def test_init_client_success(mock_binance_client, api_keys):
    """Client initializes when keys are present and the ping succeeds."""
    client = init_client()
    assert client is mock_binance_client
    client.futures_ping.assert_called_once()


def test_init_client_uses_testnet(mocker, api_keys):
    client_cls = mocker.patch("bot.client.Client")
    init_client()
    client_cls.assert_called_once_with("test_key", "test_secret", testnet=True, ping=False)


def test_init_client_public_without_keys(mocker, monkeypatch):
    """require_keys=False falls back to a keyless read-only client."""
    mocker.patch("bot.client.load_dotenv")
    monkeypatch.delenv("BINANCE_TESTNET_API_KEY", raising=False)
    monkeypatch.delenv("BINANCE_TESTNET_API_SECRET", raising=False)
    client_cls = mocker.patch("bot.client.Client")
    init_client(require_keys=False)
    client_cls.assert_called_once_with(None, None, testnet=True, ping=False)


@pytest.mark.parametrize("key, secret", [(None, None), ("k", None), (None, "s"), ("  ", "s")])
def test_init_client_missing_keys(mocker, monkeypatch, key, secret):
    """Missing or blank keys raise ValueError (and the local .env is not read)."""
    mocker.patch("bot.client.load_dotenv")
    for name, value in (("BINANCE_TESTNET_API_KEY", key), ("BINANCE_TESTNET_API_SECRET", secret)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)

    with pytest.raises(ValueError, match="API credentials not found"):
        init_client()


def test_init_client_api_failure(mock_binance_client, api_keys):
    """BinanceAPIException during ping is sanitized into a ConnectionError."""
    mock_binance_client.futures_ping.side_effect = BinanceAPIException(
        _MockResponse(), status_code=401, text=_MockResponse.text
    )
    with pytest.raises(ConnectionError, match="Failed to connect to Binance Testnet API"):
        init_client()


def test_init_client_network_failure(mock_binance_client, api_keys):
    mock_binance_client.futures_ping.side_effect = OSError("no route to host")
    with pytest.raises(ConnectionError, match="check your internet connection"):
        init_client()
