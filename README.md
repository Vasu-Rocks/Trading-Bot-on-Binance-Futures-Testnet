# Binance Futures Testnet Trading Bot

[![tests](https://github.com/Vasu-Rocks/Trading-Bot-on-Binance-Futures-Testnet/actions/workflows/tests.yml/badge.svg)](https://github.com/Vasu-Rocks/Trading-Bot-on-Binance-Futures-Testnet/actions/workflows/tests.yml)
[![Live demo](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://trading-bot-on-binance-futures-testnet-vasugoyal.streamlit.app)
[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/Vasu-Rocks/Trading-Bot-on-Binance-Futures-Testnet)

**Live demo: [trading-bot-on-binance-futures-testnet-vasugoyal.streamlit.app](https://trading-bot-on-binance-futures-testnet-vasugoyal.streamlit.app)** (check-only until you add your own Testnet keys in Settings).

A defensive trading bot that validates and places USDⓈ-M futures orders on the **Binance Futures Testnet**. It has two front ends: a command-line tool and a web app. Every order is checked against the exchange's live rules before anything is sent, so bad input is rejected locally instead of by the exchange.

![Web app checking a stop-limit order](docs/screenshots/web-stop-limit-check.png)

## Key Features

* **Four order types:** `MARKET`, `LIMIT`, `STOP_MARKET` and `STOP_LIMIT`.
* **Two interfaces:** a Typer CLI and a Streamlit web app that share the same validation and order code.
* **Exact precision:** quantities and prices are floored to the symbol's `LOT_SIZE` step and `PRICE_FILTER` tick using `Decimal`. This works for any step, including non-power-of-ten ticks such as `0.05`, and never produces floats or scientific notation.
* **Pre-flight checks:** positive values, minimum quantity, minimum order value (`MIN_NOTIONAL`, using the live mark price for market orders) and unknown symbols are all caught locally.
* **Dry run without keys:** `--dry-run` (and the web app's **Check order**) reads the public exchange rules and shows the exact payload without sending anything. No API keys are needed.
* **Keys in the web Settings:** each visitor can paste their own Testnet API keys into the sidebar. They are verified with Binance (the account's USDT balance is shown), kept only in that visitor's session memory, and never saved, logged or shared with other visitors.
* **Safe public demo:** without keys the web app is check-only. The hosted demo has no keys of its own, so nobody can trade with anyone else's account.
* **Algo Order API ready:** since 2025-12-09 Binance routes conditional orders (`STOP_MARKET`, `STOP`) through its Algo Order API, which returns `algoId` / `algoStatus` instead of `orderId` / `status`. `python-binance>=1.0.36` handles the routing, and the bot reads both response formats.
* **Audit log:** every payload, response and error is written to `trading_bot.log`.
* **Hermetic tests:** 90 `pytest` tests (CLI and web app included) mock all exchange calls, so they need no keys and no internet. They run on Linux and Windows in GitHub Actions.

---

## Screenshots

All screenshots were taken without real API keys, against the live Binance Futures Testnet rules.

### Web app

**Home, with the Settings panel on the left** (no keys, so check-only mode):

![Web app home](docs/screenshots/web-check-only-mode.png)

| Settings rejecting placeholder keys | Order rejected before sending |
| :---: | :---: |
| ![Settings with invalid keys](docs/screenshots/web-settings-invalid-keys.png) | ![Order below the minimum value](docs/screenshots/web-rejected-min-notional.png) |

The left screenshot used obviously fake keys, and the message is Binance's real answer from the Testnet.

### Command line

**Dry run:** the quantity `0.01257` is floored to the `0.0001` step and the price `58950.07` to the `0.10` tick:

![CLI dry run](docs/screenshots/cli-dry-run.png)

**Input checks:** a negative quantity, a missing trigger price, and an order below the 50 USDT minimum value:

![CLI validation errors](docs/screenshots/cli-validation-errors.png)

**Help:**

![CLI help](docs/screenshots/cli-help.png)

**Test suite:**

![Tests passing](docs/screenshots/tests-passing.png)

---

## Project Structure

```
├── bot/
│   ├── client.py          # Loads credentials, creates the testnet client, pings it
│   ├── validators.py      # Exchange filters, Decimal formatting, pre-flight checks
│   ├── orders.py          # Builds payloads, sends orders, normalises responses
│   └── logging_config.py  # File audit log (trading_bot.log)
├── cli.py                 # Command-line interface (Typer)
├── app.py                 # Web interface (Streamlit)
├── render.yaml            # Render deployment blueprint
├── tests/                 # pytest suite (client, validators, orders, CLI, web app)
├── docs/screenshots/      # Images used in this README
├── .env.example           # Credential template
├── requirements.txt       # Runtime dependencies (CLI)
├── requirements-web.txt   # + Streamlit (web app)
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
pip install -r requirements.txt        # CLI only
pip install -r requirements-web.txt    # CLI + web app
pip install -r requirements-dev.txt    # everything + tests
```

Optionally, `pip install -e .` installs a `trading-bot` command that works the same as `python cli.py`.

---

## Environment Configuration

API keys are only needed to **place** orders. Dry runs and the web app's check-only mode work without them. In the web app you can also paste keys into the Settings panel instead of using a `.env` file.

1. Create API keys at the [Binance Futures Testnet](https://testnet.binancefuture.com) (log in, then open the **API Key** tab).
2. Copy the template and fill in your keys:

```bash
cp .env.example .env      # Windows: copy .env.example .env
```

```env
BINANCE_TESTNET_API_KEY=your_actual_testnet_api_key_here
BINANCE_TESTNET_API_SECRET=your_actual_testnet_api_secret_here
# Only for the web app: let it use the keys above without the Settings panel
ALLOW_LIVE_ORDERS=true
```

The variables can also be set in the shell environment instead of in `.env`.

---

## Usage: Web App

```bash
streamlit run app.py
```

Then open http://localhost:8501. Pick a symbol, side and order type. The page shows the live mark price, minimum quantity, quantity step and minimum order value for that symbol.

* **Check order:** validates the order and shows the exact payload. It always works and never sends anything.
* **Place order:** sends the order to the Testnet. It is enabled once you have added keys in **Settings**, or when the server has keys and `ALLOW_LIVE_ORDERS=true` (see below).

### Settings: use your own API keys

1. Create Testnet keys at [testnet.binancefuture.com](https://testnet.binancefuture.com) (API Key tab).
2. Paste the **API key** and **API secret** into the **Settings** sidebar and click **Use these keys**.
3. The app checks them with Binance and shows your Testnet USDT balance. **Place order** is now enabled.
4. Click **Remove keys** (or close the tab) to forget them.

How the keys are handled:

* They are typed into masked fields, and the fields are cleared as soon as you submit.
* They are kept only in your own browser session's memory on the server. They are not written to disk or logs, not shown again (only a masked `ABCD…WXYZ`), and not visible to other visitors, who each have their own session.
* Use **Testnet keys only.** Never paste your real Binance keys into this or any demo site.

Two ways to enable live orders, so the app also works without the Settings panel:

| Method | Where the keys live | Good for |
| :--- | :--- | :--- |
| Settings panel | Your browser session only | Hosted demo, trying it quickly |
| `.env` file + `ALLOW_LIVE_ORDERS=true` | Your machine's environment | Running it locally every day |

## Usage: Command Line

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
python cli.py --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.01 --price 65000
```

### 3. Stop Market Order
Takes the trigger price via `--price` (or `--stop-price`). It becomes a market order when the trigger is reached. Binance accepts it as a conditional (algo) order, so the receipt shows an **Algo ID**.
```bash
python cli.py --symbol ETHUSDT --side BUY --type STOP_MARKET --quantity 0.1 --price 5000
```

### 4. Stop Limit Order
Requires `--stop-price` (the trigger) and `--price` (the limit price used once triggered). It is also a conditional (algo) order.
```bash
python cli.py --symbol BTCUSDT --side SELL --type STOP_LIMIT --quantity 0.01 --stop-price 59000 --price 58950
```

### Dry Run (no keys needed)
Add `--dry-run` to any order. It checks the order against the live exchange rules and prints the payload without sending it:
```bash
python cli.py --symbol BTCUSDT --side BUY --type LIMIT --quantity 0.01 --price 58950.07 --dry-run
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
| `--dry-run` | flag | No | | Validate and show the payload without sending. Works without API keys. |

`quantity × price` must also meet the symbol's minimum order value (50 USDT for BTCUSDT on the Testnet at the time of writing). Market orders are checked against the current mark price.

### Exit Codes
`0` on success, `1` on any validation, connection or exchange error. The error is shown in a red panel, and full details go to `trading_bot.log`.

---

## Deploying the Web App

### Streamlit Community Cloud (used for the live demo, no card needed)

1. Sign in at [share.streamlit.io](https://share.streamlit.io) with GitHub and choose **Create app**.
2. Pick this repository, branch `main`, main file `app.py`, and set the app URL.
3. Deploy. It installs from `requirements.txt` and redeploys on every push to `main`. Add no API keys under Secrets, so visitors use their own in Settings.

### Render

The repo includes a [`render.yaml`](render.yaml) blueprint for a Render web service. Render asks for a payment card on file even for the free plan.

1. Click the **Deploy to Render** button at the top of this page (or, in Render, choose **New → Blueprint** and select this repository).
2. Sign in with GitHub and approve. Render reads `render.yaml` and creates the service:
   * **Region:** Frankfurt. Binance blocks API requests from US IP addresses, so keep the service outside the US.
   * **Build:** `pip install -r requirements-web.txt`
   * **Start:** `streamlit run app.py --server.port $PORT --server.address 0.0.0.0`
   * **Environment:** `ALLOW_LIVE_ORDERS=false` and no API keys, so the public app starts in check-only mode. Visitors can add their own Testnet keys in Settings.
3. Wait for the first build (a few minutes), then open the `.onrender.com` link Render shows.

Every push to `main` redeploys automatically. On the free plan the service sleeps after about 15 minutes without visitors, so the first visit after that takes 30–60 seconds to wake it up.

> [!CAUTION]
> Don't add your own API keys to the Render service's environment. Anyone with the link would place orders with your account. Visitors should use the Settings panel, which keeps their keys in their own session only. Render serves the site over HTTPS, so keys are encrypted in transit.

---

## Logging

Every run appends to `trading_bot.log` in the project root: the filters used, the exact payload sent, the raw exchange response and any error with its Binance error code. Set `TRADING_BOT_LOG_FILE` to write the log elsewhere. Log files are git-ignored.

---

## Running the Test Suite

The tests mock every exchange call through fixtures. They need no API keys and no internet connection, and they do not read your `.env` file.

```bash
pip install -r requirements-dev.txt
python -m pytest -v
```

### Test Suite Map

* **`tests/test_client.py`:** credential checks (missing or blank keys), explicit keys beating the environment, testnet routing, the keyless read-only client, key verification (balance, rejected keys), and wrapping of API and network failures.
* **`tests/test_validators.py`:** step/tick flooring (including non-power-of-ten steps), positive-value, minimum-quantity and minimum-value checks (including mark price for market orders), unknown symbols, exchange-info caching, and the valid/invalid order-type and price matrix.
* **`tests/test_orders.py`:** payload shape for each order type (`newOrderRespType`, `timeInForce`, `stopPrice`), error sanitisation, and normalisation of regular and algo responses.
* **`tests/test_cli.py`:** fail-fast validation before any network call, market and algo receipts, dry run with and without keys, and error exit codes.
* **`tests/test_app.py`:** check-only vs live mode, payload display, validation errors, typed prices surviving mark-price updates, an unreachable exchange, and the Settings panel (masked fields, valid/invalid/missing keys, keys never displayed, removing keys, and keys not shared between visitors).

---

## Assumptions

1. **Testnet only:** the client is always created with `testnet=True`. Use Testnet keys, never live keys.
2. **USDⓈ-M futures, one-way mode:** orders use the default position side (`BOTH`).
3. **Working directory:** run `python cli.py` / `streamlit run app.py` from the project root, or install with `pip install -e .` and use `trading-bot` from anywhere.
4. **Credentials:** read from `.env` or the environment. `.env.example` is the template.

---

## Validation Commands

Commands for checking the bot against the Testnet by hand (1–3 need API keys):

```bash
# 1. Market buy
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01

# 2. Limit sell (above market, so it rests on the book)
python cli.py --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.01 --price 65000

# 3. Stop-limit sell (conditional / algo order)
python cli.py --symbol BTCUSDT --side SELL --type STOP_LIMIT --quantity 0.01 --stop-price 59000 --price 58950

# 4. Intentional failure (negative quantity, rejected locally)
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity -0.5
```

Pick prices near the current Testnet price. A limit or stop order priced too far from the market is rejected by Binance's `PERCENT_PRICE` filter.

---

Made by **[Vasu Goyal](https://github.com/Vasu-Rocks)**.
