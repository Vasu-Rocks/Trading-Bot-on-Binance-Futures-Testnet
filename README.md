# Binance Futures Testnet Trading Bot

[![tests](https://github.com/Vasu-Rocks/Trading-Bot-on-Binance-Futures-Testnet/actions/workflows/tests.yml/badge.svg)](https://github.com/Vasu-Rocks/Trading-Bot-on-Binance-Futures-Testnet/actions/workflows/tests.yml)

A defensive command-line trading bot that validates and places USDⓈ-M futures orders on the **Binance Futures Testnet**. It checks every order against the exchange's live rules before anything is sent, so bad input is rejected locally instead of by the exchange.

## Key Features

* **Four order types:** `MARKET`, `LIMIT`, `STOP_MARKET` and `STOP_LIMIT`.
* **Typer CLI:** options are validated with Python Enums (case-insensitive), and mismatched price/order-type combinations fail before any network call.
* **Exact precision:** quantities and prices are floored to the symbol's `LOT_SIZE` step and `PRICE_FILTER` tick using `Decimal`. This works for any step, including non-power-of-ten ticks such as `0.05`, and never produces floats or scientific notation.
* **Pre-flight checks:** positive values, minimum quantity, minimum notional (`MIN_NOTIONAL`) and unknown symbols are caught locally.
* **Dry-run mode:** `--dry-run` validates against the live rules and prints the exact payload without placing the order.
* **Algo Order API ready:** since 2025-12-09 Binance routes conditional orders (`STOP_MARKET`, `STOP`) through its Algo Order API, which returns `algoId` / `algoStatus` instead of `orderId` / `status`. `python-binance>=1.0.36` handles the routing, and the bot reads both response formats.
* **Rich terminal output:** colour-coded receipts and error panels via `rich`.
* **Audit log:** every payload, response and error is written to `trading_bot.log`.
* **Cached exchange rules:** `futures_exchange_info` is fetched once per run.
* **Hermetic tests:** 64 `pytest` tests mock all exchange calls, so they need no keys and no internet. They run on Linux and Windows in GitHub Actions.

---

## Project Structure

```
├── bot/
│   ├── client.py          # Loads credentials, creates the testnet client, pings it
│   ├── validators.py      # Exchange filters, Decimal formatting, pre-flight checks
│   ├── orders.py          # Builds payloads, sends orders, normalises responses
│   └── logging_config.py  # File audit log (trading_bot.log)
├── cli.py                 # Typer entry point
├── tests/                 # pytest suite (client, validators, orders, CLI)
├── .env.example           # Credential template
├── requirements.txt       # Runtime dependencies
└── requirements-dev.txt   # + test dependencies
```

---

## Installation & Setup

### 1. Prerequisites
Python **3.10+**.

### 2. Clone and Navigate
```bash
git clone https://github.com/Vasu-Rocks/Trading-Bot-on-Binance-Futures-Testnet.git
cd Trading-Bot-on-Binance-Futures-Testnet
```

### 3. Create a Virtual Environment
```bash
python -m venv venv

# Windows (PowerShell)
venv\Scripts\Activate.ps1
# Windows (CMD)
venv\Scripts\activate.bat
# macOS / Linux
source venv/bin/activate
```

### 4. Install Dependencies
```bash
pip install -r requirements.txt        # to run the bot
pip install -r requirements-dev.txt    # to also run the tests
```

Optionally, `pip install -e .` installs a `trading-bot` command that works the same as `python cli.py`.

---

## Environment Configuration

1. Create API keys at the [Binance Futures Testnet](https://testnet.binancefuture.com) (log in, then open the **API Key** tab).
2. Copy the template and fill in your keys:

```bash
cp .env.example .env      # Windows: copy .env.example .env
```

```env
BINANCE_TESTNET_API_KEY=your_actual_testnet_api_key_here
BINANCE_TESTNET_API_SECRET=your_actual_testnet_api_secret_here
```

The variables can also be set in the shell environment instead of in `.env`.

> [!WARNING]
> `.env` contains private credentials. It is listed in `.gitignore` and must never be committed.

---

## Usage

The app has a single command, so options go straight after `cli.py`:

```bash
python cli.py --help
```

### 1. Market Order
Fills immediately at the market price. The receipt shows the executed quantity and average fill price. A `--price` is rejected.
```bash
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01
```

### 2. Limit Order
Requires `--price`. Placed as Good-Till-Cancelled (`GTC`).
```bash
python cli.py --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.01 --price 125000
```

### 3. Stop Market Order
Takes the trigger price via `--price` (or `--stop-price`). It becomes a market order when the trigger is reached. Binance accepts it as a conditional (algo) order, so the receipt shows an **Algo ID**.
```bash
python cli.py --symbol ETHUSDT --side BUY --type STOP_MARKET --quantity 0.1 --price 5000
```

### 4. Stop Limit Order
Requires `--stop-price` (the trigger) and `--price` (the limit price used once triggered). It is also a conditional (algo) order.
```bash
python cli.py --symbol BTCUSDT --side SELL --type STOP_LIMIT --quantity 0.01 --stop-price 90000 --price 89900
```

### Dry Run
Add `--dry-run` to any order. It checks the order against the live exchange rules and prints the payload without sending it:
```bash
python cli.py --symbol BTCUSDT --side BUY --type LIMIT --quantity 0.01 --price 95000.07 --dry-run
```

### Parameter Reference

| Option | Type | Required | Allowed Values | Description |
| :--- | :--- | :--- | :--- | :--- |
| `--symbol` | `STR` | Yes | e.g. `BTCUSDT`, `ETHUSDT` | Trading pair (case-insensitive). |
| `--side` | `ENUM` | Yes | `BUY`, `SELL` | Order direction. |
| `--type` | `ENUM` | Yes | `MARKET`, `LIMIT`, `STOP_MARKET`, `STOP_LIMIT` | Order type. |
| `--quantity` | `FLOAT` | Yes | > 0 | Size in the base asset. Floored to `stepSize`; must meet `minQty`. |
| `--price` | `FLOAT` | Depends | > 0 | Limit price (`LIMIT`, `STOP_LIMIT`) or trigger (`STOP_MARKET`). Floored to `tickSize`. |
| `--stop-price` | `FLOAT` | Depends | > 0 | Trigger price for `STOP_LIMIT` (alternative to `--price` for `STOP_MARKET`). |
| `--dry-run` | flag | No | | Validate and show the payload without sending. |

When a price is known, `quantity × price` must also meet the symbol's minimum notional (100 USDT for BTCUSDT on the testnet).

### Exit Codes
`0` on success, `1` on any validation, connection or exchange error. The error is shown in a red panel, and full details go to `trading_bot.log`.

---

## Logging

Every run appends to `trading_bot.log` in the project root: the filters used, the exact payload sent, the raw exchange response and any error with its Binance error code. Set `TRADING_BOT_LOG_FILE` to write the log elsewhere. Log files are git-ignored.

---

## Running the Test Suite

The tests mock every exchange call through fixtures. They need no API keys and no internet connection, and they do not read your `.env` file.

```bash
python -m pytest -v
```

### Test Suite Map

* **`tests/test_client.py`:** credential checks (missing or blank keys), testnet routing, and wrapping of API and network failures.
* **`tests/test_validators.py`:** step/tick flooring (including non-power-of-ten steps), positive-value, minimum-quantity and minimum-notional checks, unknown symbols, exchange-info caching, and the valid/invalid order-type and price matrix.
* **`tests/test_orders.py`:** payload shape for each order type (`newOrderRespType`, `timeInForce`, `stopPrice`), error sanitisation, and normalisation of regular and algo responses.
* **`tests/test_cli.py`:** fail-fast validation before any network call, market and algo receipts, dry-run, and error exit codes.

---

## Assumptions

1. **Testnet only:** the client is always created with `testnet=True`. Use Testnet keys, never live keys.
2. **USDⓈ-M futures, one-way mode:** orders use the default position side (`BOTH`).
3. **Working directory:** run `python cli.py` from the project root, or install with `pip install -e .` and use `trading-bot` from anywhere.
4. **Credentials:** read from `.env` or the environment. `.env.example` is the template.

---

## Validation Commands

Commands for checking the bot against the Testnet by hand:

```bash
# 1. Market buy
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01

# 2. Limit sell (above market, so it rests on the book)
python cli.py --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.01 --price 125000

# 3. Stop-limit sell (conditional / algo order)
python cli.py --symbol BTCUSDT --side SELL --type STOP_LIMIT --quantity 0.01 --stop-price 90000 --price 89900

# 4. Intentional failure (negative quantity, rejected locally)
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity -0.5
```

Pick prices near the current testnet price. A limit or stop order priced too far from the market is rejected by Binance's `PERCENT_PRICE` filter.
