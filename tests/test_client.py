import pytest
from binance.exceptions import BinanceAPIException

from bot.client import init_client, verify_credentials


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


def test_init_client_prefers_explicit_keys_over_env(mocker, api_keys):
    """Keys passed in (e.g. from the web Settings) win over the environment."""
    client_cls = mocker.patch("bot.client.Client")
    init_client(api_key=" typed_key ", api_secret=" typed_secret ")
    client_cls.assert_called_once_with("typed_key", "typed_secret", testnet=True, ping=False)


def test_verify_credentials_returns_usdt_balance(mock_binance_client):
    assert verify_credentials(mock_binance_client) == "15000.50"


def test_verify_credentials_without_usdt_asset(mock_binance_client):
    mock_binance_client.futures_account_balance.return_value = [{"asset": "BNB", "balance": "1"}]
    assert verify_credentials(mock_binance_client) == "0"


def test_verify_credentials_rejected_keys(mock_binance_client):
    text = '{"code": -2015, "msg": "Invalid API-key, IP, or permissions for action"}'
    mock_binance_client.futures_account_balance.side_effect = BinanceAPIException(
        _MockResponse(), status_code=401, text=text
    )
    with pytest.raises(ValueError, match="Binance rejected these keys.*testnet.binancefuture.com") as exc:
        verify_credentials(mock_binance_client)
    assert ".." not in str(exc.value)   # Binance's own message already ends with a full stop


def test_verify_credentials_network_error(mock_binance_client):
    mock_binance_client.futures_account_balance.side_effect = OSError("down")
    with pytest.raises(ValueError, match="Could not verify the keys"):
        verify_credentials(mock_binance_client)
