import os
from typing import Optional

from binance.client import Client
from binance.exceptions import BinanceAPIException, BinanceRequestException
from dotenv import load_dotenv

from .logging_config import logger


def get_credentials() -> tuple[str, str]:
    """Returns (api_key, api_secret) from the environment / .env; blanks if unset."""
    load_dotenv()
    api_key = os.getenv("BINANCE_TESTNET_API_KEY", "").strip()
    api_secret = os.getenv("BINANCE_TESTNET_API_SECRET", "").strip()
    return api_key, api_secret


def has_credentials() -> bool:
    api_key, api_secret = get_credentials()
    return bool(api_key and api_secret)


def init_client(
    require_keys: bool = True,
    api_key: Optional[str] = None,
    api_secret: Optional[str] = None,
) -> Client:
    """
    Initializes the Binance Futures Testnet client and performs a health check.

    testnet=True makes python-binance route futures calls to
    https://testnet.binancefuture.com, so no base URL needs to be configured.

    Keys come from api_key/api_secret when both are given (e.g. typed into the
    web app's Settings), otherwise from the environment / .env.

    With require_keys=False and no keys configured, a public (read-only)
    client is returned. It can read exchange rules and prices, which is all
    a dry run needs, but it cannot place orders.
    """
    if not (api_key and api_secret):
        api_key, api_secret = get_credentials()
    api_key, api_secret = api_key.strip(), api_secret.strip()

    if not api_key or not api_secret:
        if require_keys:
            logger.error("API keys missing from environment / .env")
            raise ValueError(
                "API credentials not found. Copy .env.example to .env and add your Testnet keys."
            )
        logger.info("No API keys configured; using a public read-only client.")
        api_key = api_secret = None

    try:
        # ping=False skips python-binance's spot ping; we ping futures below.
        client = Client(api_key, api_secret, testnet=True, ping=False)

        # Health Check (Ping)
        client.futures_ping()
        logger.debug("Successfully pinged Binance Futures Testnet.")
        return client
    except BinanceAPIException as e:
        logger.error(f"Binance API error during health check: {e.message} (Code: {e.code})")
        raise ConnectionError(
            "Failed to connect to Binance Testnet API. Please verify your keys and network."
        ) from e
    except (BinanceRequestException, Exception) as e:
        logger.error(f"Network or system error during health check: {e}")
        raise ConnectionError(
            "Failed to connect to Binance Testnet. Please check your internet connection."
        ) from e


def verify_credentials(client: Client) -> str:
    """
    Confirms the keys work by calling a signed endpoint (a ping doesn't check
    keys). Returns the account's USDT balance as a string, e.g. "15000.00".
    Raises ValueError with a safe message (never containing the keys).
    """
    try:
        balances = client.futures_account_balance()
    except BinanceAPIException as e:
        logger.error(f"Key check rejected: {e.message} (Code: {e.code})")
        raise ValueError(
            f"Binance rejected these keys: {str(e.message).rstrip('. ')}. "
            "Use keys from testnet.binancefuture.com (not your real Binance keys)."
        ) from e
    except Exception as e:
        logger.error(f"Key check failed: {e}")
        raise ValueError("Could not verify the keys. Please check your connection.") from e

    for asset in balances:
        if asset.get("asset") == "USDT":
            return str(asset.get("balance", "0"))
    return "0"
