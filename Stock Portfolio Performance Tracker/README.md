# Stock Portfolio Performance Tracker

A Python 3 command-line investment portfolio tracking utility that computes real-time portfolio valuation, per-holding percentage gain/loss, total invested capital vs. current market value, and persists performance logs to `portfolio_summary.csv` using Python's built-in `csv` module.

## Features

- **Dictionary-Based Position Management**: Stores holdings in a structured Python dictionary (`ticker -> {shares, buy_price, invested_capital}`) with automatic weighted-average cost basis calculation when adding multiple lots of the same ticker.
- **Full S&P 500 Dataset Integration (`sp500_tickers.csv`)**: Validates and enriches holdings with company names and GICS sectors across all 500+ S&P 500 constituents, with built-in interactive search by ticker, company name, or sector.
- **Flexible Price Lookup**:
  - **Auto Mode (default)**: Attempts live market price lookup via `yfinance` or `requests` (Yahoo Finance chart API + Stooq backup, including dot-to-hyphen ticker normalization for symbols like `BRK.B`), falling back cleanly to CSV or manual entry when offline.
  - **Offline Mode (`--offline` / `--source csv`)**: Uses prices from a price-enabled `--prices-csv` or falls back to `sample_prices.csv`.
  - **Manual Fallback**: Prompts interactively for the current price if a ticker price is unavailable online or in CSV.
- **Formatted Console Output**: Displays a cleanly aligned performance table with per-holding gain/loss (`$` and `%`), total invested capital, current market value, net return, and best/worst performers.
- **Automatic CSV Logging**: Persists results to `portfolio_summary.csv` using Python's standard `csv.DictWriter` (with optional `--append` mode for ongoing performance logs).

## Project Structure

```text
.
├── portfolio.py           # Main portfolio tracker CLI & evaluation engine
├── sp500_tickers.csv      # S&P 500 ticker dataset (Symbol, Security, GICS Sector, ...)
├── sample_prices.csv      # Sample reference prices for offline testing/demo runs
├── portfolio_summary.csv  # Generated portfolio valuation & performance log
├── test_portfolio.py      # Unit test suite (unittest)
├── requirements.txt       # Optional live-lookup dependencies
└── README.md              # Project documentation
```

## Quick Start

### 1. Interactive Mode (Recommended)

```bash
python portfolio.py
```

Follow the console menu to enter ticker symbols, buy prices, and share quantities (or load the sample S&P 500 demo holdings, or search `sp500_tickers.csv`). Your valuation report is printed to the terminal and automatically saved to `portfolio_summary.csv`.

### 2. Command-Line Options

Run with the built-in sample portfolio (offline sample prices):

```bash
python portfolio.py --demo --offline
```

Evaluate specific holdings directly from the command line (using live prices when online):

```bash
python portfolio.py --holding AAPL:195:10 --holding MSFT:410:5 --holding NVDA:118.5:15
```

Append new runs to `portfolio_summary.csv` instead of overwriting:

```bash
python portfolio.py --demo --offline --append
```

Use a custom ticker/price CSV dataset:

```bash
python portfolio.py --prices-csv path/to/your_sp500.csv --offline
```

## CSV Output Schema (`portfolio_summary.csv`)

| Column | Description |
| --- | --- |
| `Timestamp` | Evaluation date and time (`YYYY-MM-DD HH:MM:SS`) |
| `Ticker` | Stock symbol (or `PORTFOLIO_TOTAL` for the summary row) |
| `Company_Name` | Company name from `sp500_tickers.csv` |
| `Sector` | GICS Sector from `sp500_tickers.csv` |
| `Shares` | Total shares held |
| `Buy_Price` | Average purchase price per share |
| `Current_Price` | Latest looked-up market price |
| `Invested_Capital` | Total cost basis (`Shares * Buy_Price`) |
| `Market_Value` | Current position value (`Shares * Current_Price`) |
| `Gain_Loss_Amount` | Unrealized profit or loss (`Market_Value - Invested_Capital`) |
| `Gain_Loss_Percent` | Percentage gain or loss |
| `Price_Source` | `LIVE (yfinance)`, `LIVE (requests)`, `LIVE (stooq)`, `CSV`, `SAMPLE_CSV`, or `MANUAL` |

## Running Tests

```bash
python -m unittest discover -v
```
