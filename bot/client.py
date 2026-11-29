import os

from binance.client import Client
from binance.exceptions import BinanceAPIException, BinanceRequestException
from dotenv import load_dotenv

from .logging_config import logger


def init_client() -> Client:
    """
    Initializes the Binance Futures Testnet client and performs a health check.

    testnet=True makes python-binance route futures calls to
    https://testnet.binancefuture.com, so no base URL needs to be configured.
    """
    load_dotenv()

    api_key = os.getenv("BINANCE_TESTNET_API_KEY", "").strip()
    api_secret = os.getenv("BINANCE_TESTNET_API_SECRET", "").strip()

    if not api_key or not api_secret:
        logger.error("API keys missing from environment / .env")
        raise ValueError("API credentials not found. Copy .env.example to .env and add your Testnet keys.")

    try:
        # Initialize client with testnet routing enabled
        client = Client(api_key, api_secret, testnet=True)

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
