import logging
import os
from pathlib import Path

DEFAULT_LOG_FILE = Path(__file__).resolve().parent.parent / "trading_bot.log"


def setup_logging() -> logging.Logger:
    """
    Configures the 'trading_bot' logger with a file handler (full audit trail).

    The terminal output is handled by the CLI's rich panels, so no console
    handler is attached; that keeps errors from being printed twice.
    Set TRADING_BOT_LOG_FILE to write the log somewhere else.
    """
    log_file = Path(os.getenv("TRADING_BOT_LOG_FILE") or DEFAULT_LOG_FILE)

    logger = logging.getLogger("trading_bot")
    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    # Avoid adding handlers multiple times
    if logger.handlers:
        return logger

    log_file.parent.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter("%(asctime)s | %(levelname)-8s | %(module)s | %(message)s")

    # delay=True: the file is only created once something is logged.
    file_handler = logging.FileHandler(log_file, encoding="utf-8", delay=True)
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    return logger


logger = setup_logging()
