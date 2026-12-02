#!/usr/bin/env python3
"""Stock Portfolio Performance Tracker.

Allows users to enter stock ticker symbols, buy prices, and share quantities,
validates/enriches metadata from the S&P 500 ticker dataset (sp500_tickers.csv),
looks up current market prices (live via yfinance/requests or from a reference
CSV), computes portfolio valuation and per-holding gain/loss, displays a
formatted console report, and automatically logs results to
'portfolio_summary.csv' using Python's built-in csv module.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime
from importlib import import_module
import os
from pathlib import Path
import sys
from typing import Any, Callable

try:
    requests: Any = import_module("requests")
except ImportError:  # pragma: no cover - optional dependency
    requests = None

try:
    yf: Any = import_module("yfinance")
except ImportError:  # pragma: no cover - optional dependency
    yf = None


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_PRICE_CSV = BASE_DIR / "sp500_tickers.csv"
DEFAULT_SAMPLE_PRICES_CSV = BASE_DIR / "sample_prices.csv"
DEFAULT_OUTPUT_CSV = BASE_DIR / "portfolio_summary.csv"

SUMMARY_FIELDNAMES = [
    "Timestamp",
    "Ticker",
    "Company_Name",
    "Sector",
    "Shares",
    "Buy_Price",
    "Current_Price",
    "Invested_Capital",
    "Market_Value",
    "Gain_Loss_Amount",
    "Gain_Loss_Percent",
    "Price_Source",
]

SAMPLE_DEMO_HOLDINGS: list[tuple[str, float, float]] = [
    ("AAPL", 195.00, 10.0),
    ("MSFT", 410.00, 5.0),
    ("NVDA", 118.50, 15.0),
    ("GOOGL", 182.00, 8.0),
    ("AMZN", 188.00, 12.0),
]


def _supports_color() -> bool:
    """Return True when stdout supports ANSI color escape sequences."""
    if os.environ.get("NO_COLOR"):
        return False
    if not sys.stdout.isatty():
        return False
    return (
        os.name != "nt"
        or "WT_SESSION" in os.environ
        or "ANSICON" in os.environ
        or os.environ.get("TERM_PROGRAM") == "vscode"
    )


def _colorize(text: str, code: str, enabled: bool) -> str:
    """Wrap text in an ANSI color code when color output is enabled."""
    if not enabled:
        return text
    return f"\033[{code}m{text}\033[0m"


def normalize_ticker(ticker: str) -> str:
    """Normalize and validate a stock ticker symbol."""
    cleaned = ticker.strip().upper()
    if not cleaned:
        raise ValueError("Ticker symbol cannot be empty.")
    allowed_extra = {".", "-", "^"}
    if not all(ch.isalnum() or ch in allowed_extra for ch in cleaned):
        raise ValueError(f"Invalid ticker symbol '{ticker}'. Use letters, digits, '.', or '-'.")
    return cleaned


def _to_yahoo_symbol(ticker: str) -> str:
    """Convert dot-separated share classes (e.g. BRK.B) to Yahoo Finance hyphen format."""
    return ticker.replace(".", "-")


def add_position(
    portfolio: dict[str, dict[str, float]],
    ticker: str,
    buy_price: float,
    shares: float,
) -> dict[str, float]:
    """Add a stock position to the portfolio dictionary.

    If the ticker already exists in the portfolio, shares are accumulated and
    the buy price is updated to the weighted average cost basis.
    """
    symbol = normalize_ticker(ticker)
    if buy_price <= 0:
        raise ValueError("Buy price must be greater than 0.")
    if shares <= 0:
        raise ValueError("Share quantity must be greater than 0.")

    new_cost = buy_price * shares
    if symbol in portfolio:
        existing = portfolio[symbol]
        total_shares = existing["shares"] + shares
        total_invested = existing["invested_capital"] + new_cost
        existing["shares"] = total_shares
        existing["invested_capital"] = total_invested
        existing["buy_price"] = total_invested / total_shares
    else:
        portfolio[symbol] = {
            "shares": float(shares),
            "buy_price": float(buy_price),
            "invested_capital": float(new_cost),
        }
    return portfolio[symbol]


def load_reference_prices(
    csv_path: Path | str = DEFAULT_PRICE_CSV,
    fallback_prices_csv: Path | str | None = None,
) -> dict[str, dict[str, Any]]:
    """Load ticker metadata and optional prices from a CSV file.

    Supports S&P 500 directory CSVs (Symbol, Security, GICS Sector, GICS Sub-Industry, ...)
    as well as price-enabled CSVs (Current_Price / Price / Close / Last).
    Optionally merges offline fallback prices from `fallback_prices_csv`.
    """
    path = Path(csv_path)
    records: dict[str, dict[str, Any]] = {}

    if path.exists():
        with path.open("r", newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames:
                field_map = {name.strip().lower(): name for name in reader.fieldnames}
                symbol_col = next(
                    (field_map[k] for k in ("symbol", "ticker", "stock", "code") if k in field_map),
                    None,
                )
                price_col = next(
                    (
                        field_map[k]
                        for k in ("current_price", "price", "close", "last", "last_price", "last sale")
                        if k in field_map
                    ),
                    None,
                )
                name_col = next(
                    (field_map[k] for k in ("name", "company", "company_name", "security") if k in field_map),
                    None,
                )
                sector_col = next(
                    (field_map[k] for k in ("sector", "gics sector", "industry") if k in field_map),
                    None,
                )
                sub_industry_col = next(
                    (field_map[k] for k in ("gics sub-industry", "sub_industry", "sub-industry") if k in field_map),
                    None,
                )

                if symbol_col:
                    for row in reader:
                        raw_symbol = (row.get(symbol_col) or "").strip().upper()
                        if not raw_symbol:
                            continue

                        parsed_price: float | None = None
                        if price_col:
                            raw_price = (row.get(price_col) or "").strip().replace("$", "").replace(",", "")
                            if raw_price:
                                try:
                                    candidate = float(raw_price)
                                    if candidate > 0:
                                        parsed_price = candidate
                                except ValueError:
                                    parsed_price = None

                        records[raw_symbol] = {
                            "price": parsed_price,
                            "sample_price": None,
                            "name": (row.get(name_col) or "").strip() if name_col else "",
                            "sector": (row.get(sector_col) or "").strip() if sector_col else "",
                            "sub_industry": (row.get(sub_industry_col) or "").strip() if sub_industry_col else "",
                        }

    if fallback_prices_csv is not None:
        fallback_path = Path(fallback_prices_csv)
        if fallback_path.exists() and fallback_path.resolve() != path.resolve():
            fallback_data = load_reference_prices(fallback_path, fallback_prices_csv=None)
            for sym, info in fallback_data.items():
                if sym in records:
                    records[sym]["sample_price"] = info.get("price")
                    if not records[sym]["name"]:
                        records[sym]["name"] = info.get("name", "")
                    if not records[sym]["sector"]:
                        records[sym]["sector"] = info.get("sector", "")
                else:
                    records[sym] = {
                        "price": None,
                        "sample_price": info.get("price"),
                        "name": info.get("name", ""),
                        "sector": info.get("sector", ""),
                        "sub_industry": info.get("sub_industry", ""),
                    }

    return records


def _fetch_stooq_price(symbol: str, timeout: float) -> float | None:
    """Fallback US equity price lookup from Stooq CSV endpoint via requests."""
    if requests is None:
        return None
    stooq_symbol = f"{_to_yahoo_symbol(symbol).lower()}.us"
    url = "https://stooq.com/q/l/"
    try:
        resp = requests.get(
            url,
            params={"s": stooq_symbol, "f": "sd2t2ohlcv", "h": "", "e": "csv"},
            headers={"User-Agent": "Mozilla/5.0 (compatible; PortfolioTracker/1.0)"},
            timeout=timeout,
        )
        if resp.status_code != 200:
            return None
        rows = list(csv.DictReader(resp.text.splitlines()))
        if not rows:
            return None
        raw_close = (rows[0].get("Close") or "").strip()
        if raw_close and raw_close.upper() != "N/D":
            price = float(raw_close)
            if price > 0:
                return price
    except Exception:
        return None
    return None


def fetch_live_price(ticker: str, timeout: float = 3.0) -> tuple[float | None, str]:
    """Attempt to fetch the latest market price for a ticker via yfinance or requests.

    Returns a tuple of (price, source_label). Returns (None, "") if unavailable.
    """
    symbol = normalize_ticker(ticker)
    yahoo_symbol = _to_yahoo_symbol(symbol)

    # 1. Try yfinance if installed
    if yf is not None:
        try:
            ticker_obj = yf.Ticker(yahoo_symbol)
            fast_info = getattr(ticker_obj, "fast_info", None)
            if fast_info and fast_info.get("lastPrice"):
                price = float(fast_info["lastPrice"])
                if price > 0:
                    return price, "LIVE (yfinance)"
            hist = ticker_obj.history(period="1d")
            if not hist.empty:
                price = float(hist["Close"].iloc[-1])
                if price > 0:
                    return price, "LIVE (yfinance)"
        except Exception:
            pass

    # 2. Try Yahoo Finance chart endpoint via requests
    if requests is not None:
        headers = {"User-Agent": "Mozilla/5.0 (compatible; PortfolioTracker/1.0)"}
        for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
            url = f"https://{host}/v8/finance/chart/{yahoo_symbol}"
            try:
                resp = requests.get(
                    url,
                    params={"interval": "1d", "range": "1d"},
                    headers=headers,
                    timeout=timeout,
                )
                if resp.status_code == 200:
                    payload = resp.json()
                    results = payload.get("chart", {}).get("result") or []
                    if results:
                        meta = results[0].get("meta", {})
                        raw_price = meta.get("regularMarketPrice") or meta.get("previousClose")
                        if raw_price is not None and float(raw_price) > 0:
                            return float(raw_price), "LIVE (requests)"
            except Exception:
                continue

        # 3. Try Stooq CSV quote endpoint via requests
        stooq_price = _fetch_stooq_price(symbol, timeout=timeout)
        if stooq_price is not None:
            return stooq_price, "LIVE (stooq)"

    return None, ""


def resolve_current_price(
    ticker: str,
    reference_prices: dict[str, dict[str, Any]],
    mode: str = "auto",
    manual_prompt: Callable[[str, float | None], float | None] | None = None,
) -> tuple[float, str, str, str]:
    """Resolve current price, price source, company name, and sector for a ticker.

    Args:
        ticker: Stock symbol.
        reference_prices: Mapping loaded from the S&P 500 reference CSV.
        mode: 'auto' (live then CSV), 'csv' (CSV only), or 'live' (live only).
        manual_prompt: Optional callback(symbol, sample_price) if lookups fail.

    Returns:
        Tuple of (current_price, price_source, company_name, sector).
    """
    symbol = normalize_ticker(ticker)
    ref_entry = reference_prices.get(symbol, {})
    company_name = ref_entry.get("name", "") or symbol
    sector = ref_entry.get("sector", "") or "N/A"
    csv_price = ref_entry.get("price")
    sample_price = ref_entry.get("sample_price")

    if mode in ("auto", "live"):
        live_price, live_source = fetch_live_price(symbol)
        if live_price is not None:
            return live_price, live_source, company_name, sector

    if mode in ("auto", "csv"):
        if csv_price is not None and csv_price > 0:
            return float(csv_price), "CSV", company_name, sector

    if mode == "csv" and sample_price is not None and sample_price > 0:
        return float(sample_price), "SAMPLE_CSV", company_name, sector

    if manual_prompt is not None:
        entered = manual_prompt(symbol, sample_price)
        if entered is not None and entered > 0:
            source_label = "SAMPLE_CSV" if (sample_price and abs(entered - sample_price) < 1e-9) else "MANUAL"
            return float(entered), source_label, company_name, sector

    if mode == "auto" and sample_price is not None and sample_price > 0:
        return float(sample_price), "SAMPLE_CSV", company_name, sector

    raise LookupError(
        f"Unable to determine current price for '{symbol}' using mode='{mode}'."
    )


def evaluate_portfolio(
    portfolio: dict[str, dict[str, float]],
    reference_prices: dict[str, dict[str, Any]],
    mode: str = "auto",
    manual_prompt: Callable[[str, float | None], float | None] | None = None,
    timestamp: str | None = None,
) -> dict[str, Any]:
    """Compute valuation and gain/loss metrics for every holding and the total portfolio."""
    if not portfolio:
        raise ValueError("Portfolio is empty. Add at least one holding before evaluating.")

    ts = timestamp or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    holdings: list[dict[str, Any]] = []
    total_invested = 0.0
    total_market_value = 0.0

    for ticker, pos in sorted(portfolio.items()):
        shares = float(pos["shares"])
        buy_price = float(pos["buy_price"])
        invested_capital = shares * buy_price

        current_price, price_source, company_name, sector = resolve_current_price(
            ticker,
            reference_prices=reference_prices,
            mode=mode,
            manual_prompt=manual_prompt,
        )

        market_value = shares * current_price
        gain_loss_amount = market_value - invested_capital
        gain_loss_percent = (
            ((current_price - buy_price) / buy_price) * 100.0 if buy_price > 0 else 0.0
        )

        total_invested += invested_capital
        total_market_value += market_value

        holdings.append(
            {
                "timestamp": ts,
                "ticker": ticker,
                "company_name": company_name,
                "sector": sector,
                "shares": shares,
                "buy_price": buy_price,
                "current_price": current_price,
                "invested_capital": invested_capital,
                "market_value": market_value,
                "gain_loss_amount": gain_loss_amount,
                "gain_loss_percent": gain_loss_percent,
                "price_source": price_source,
            }
        )

    total_gain_loss_amount = total_market_value - total_invested
    total_gain_loss_percent = (
        (total_gain_loss_amount / total_invested) * 100.0 if total_invested > 0 else 0.0
    )

    return {
        "timestamp": ts,
        "holdings": holdings,
        "total_invested": total_invested,
        "total_market_value": total_market_value,
        "total_gain_loss_amount": total_gain_loss_amount,
        "total_gain_loss_percent": total_gain_loss_percent,
    }


def write_portfolio_csv(
    report: dict[str, Any],
    output_path: Path | str = DEFAULT_OUTPUT_CSV,
    append: bool = False,
) -> Path:
    """Persist portfolio evaluation results to CSV using Python's built-in csv module."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    file_exists = path.exists() and path.stat().st_size > 0
    file_mode = "a" if append else "w"

    with path.open(file_mode, newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=SUMMARY_FIELDNAMES)
        if not append or not file_exists:
            writer.writeheader()

        for item in report["holdings"]:
            writer.writerow(
                {
                    "Timestamp": item["timestamp"],
                    "Ticker": item["ticker"],
                    "Company_Name": item["company_name"],
                    "Sector": item["sector"],
                    "Shares": f"{item['shares']:.4f}".rstrip("0").rstrip("."),
                    "Buy_Price": f"{item['buy_price']:.2f}",
                    "Current_Price": f"{item['current_price']:.2f}",
                    "Invested_Capital": f"{item['invested_capital']:.2f}",
                    "Market_Value": f"{item['market_value']:.2f}",
                    "Gain_Loss_Amount": f"{item['gain_loss_amount']:.2f}",
                    "Gain_Loss_Percent": f"{item['gain_loss_percent']:.2f}%",
                    "Price_Source": item["price_source"],
                }
            )

        writer.writerow(
            {
                "Timestamp": report["timestamp"],
                "Ticker": "PORTFOLIO_TOTAL",
                "Company_Name": f"{len(report['holdings'])} Holdings",
                "Sector": "-",
                "Shares": "-",
                "Buy_Price": "-",
                "Current_Price": "-",
                "Invested_Capital": f"{report['total_invested']:.2f}",
                "Market_Value": f"{report['total_market_value']:.2f}",
                "Gain_Loss_Amount": f"{report['total_gain_loss_amount']:.2f}",
                "Gain_Loss_Percent": f"{report['total_gain_loss_percent']:.2f}%",
                "Price_Source": "-",
            }
        )

    return path


def _fmt_signed_currency(value: float) -> str:
    sign = "+" if value > 0 else "-" if value < 0 else ""
    return f"{sign}${abs(value):,.2f}"


def _fmt_signed_percent(value: float) -> str:
    sign = "+" if value > 0 else "-" if value < 0 else ""
    return f"{sign}{abs(value):.2f}%"


def format_portfolio_report(report: dict[str, Any], use_color: bool | None = None) -> str:
    """Build a cleanly aligned console report for the evaluated portfolio."""
    color_enabled = _supports_color() if use_color is None else use_color

    headers = [
        ("Ticker", 8, "<"),
        ("Shares", 10, ">"),
        ("Buy Price", 12, ">"),
        ("Curr Price", 12, ">"),
        ("Invested", 14, ">"),
        ("Market Val", 14, ">"),
        ("Gain/Loss ($)", 15, ">"),
        ("Gain/Loss (%)", 14, ">"),
        ("Source", 15, "<"),
    ]

    header_line = "  ".join(f"{name:{align}{width}}" for name, width, align in headers)
    divider = "-" * len(header_line)
    heavy_divider = "=" * len(header_line)

    lines = [
        "",
        heavy_divider,
        f"STOCK PORTFOLIO PERFORMANCE REPORT  |  {report['timestamp']}",
        heavy_divider,
        header_line,
        divider,
    ]

    for item in report["holdings"]:
        gl_amt = item["gain_loss_amount"]
        gl_pct = item["gain_loss_percent"]
        amt_str = _fmt_signed_currency(gl_amt)
        pct_str = _fmt_signed_percent(gl_pct)

        amt_padded = f"{amt_str:>15}"
        pct_padded = f"{pct_str:>14}"
        if gl_amt > 0:
            amt_padded = _colorize(amt_padded, "32", color_enabled)
            pct_padded = _colorize(pct_padded, "32", color_enabled)
        elif gl_amt < 0:
            amt_padded = _colorize(amt_padded, "31", color_enabled)
            pct_padded = _colorize(pct_padded, "31", color_enabled)

        shares_str = f"{item['shares']:,.4f}".rstrip("0").rstrip(".")
        row_parts = [
            f"{item['ticker']:<8}",
            f"{shares_str:>10}",
            f"${item['buy_price']:>10,.2f}",
            f"${item['current_price']:>10,.2f}",
            f"${item['invested_capital']:>12,.2f}",
            f"${item['market_value']:>12,.2f}",
            amt_padded,
            pct_padded,
            f"{item['price_source']:<15}",
        ]
        lines.append("  ".join(row_parts))

    total_gl = report["total_gain_loss_amount"]
    total_pct = report["total_gain_loss_percent"]
    total_gl_str = _fmt_signed_currency(total_gl)
    total_pct_str = _fmt_signed_percent(total_pct)
    if total_gl > 0:
        total_gl_str = _colorize(total_gl_str, "32;1", color_enabled)
        total_pct_str = _colorize(total_pct_str, "32;1", color_enabled)
    elif total_gl < 0:
        total_gl_str = _colorize(total_gl_str, "31;1", color_enabled)
        total_pct_str = _colorize(total_pct_str, "31;1", color_enabled)

    best = max(report["holdings"], key=lambda h: h["gain_loss_percent"])
    worst = min(report["holdings"], key=lambda h: h["gain_loss_percent"])

    lines.extend(
        [
            divider,
            f"Total Invested Capital : ${report['total_invested']:,.2f}",
            f"Current Market Value   : ${report['total_market_value']:,.2f}",
            f"Total Net Gain/Loss    : {total_gl_str} ({total_pct_str})",
            f"Best Performer         : {best['ticker']} ({_fmt_signed_percent(best['gain_loss_percent'])})",
            f"Worst Performer        : {worst['ticker']} ({_fmt_signed_percent(worst['gain_loss_percent'])})",
            heavy_divider,
        ]
    )

    return "\n".join(lines)


def _prompt_positive_float(prompt_text: str) -> float:
    """Prompt the user until they provide a valid positive float."""
    while True:
        raw = input(prompt_text).strip().replace("$", "").replace(",", "")
        try:
            value = float(raw)
            if value <= 0:
                print("  Please enter a number greater than 0.")
                continue
            return value
        except ValueError:
            print("  Invalid number. Please try again (e.g., 150.25).")


def _prompt_manual_price(ticker: str, sample_price: float | None = None) -> float | None:
    """Interactive fallback when a ticker price is not found online or in the primary CSV."""
    print(f"  Live/CSV price for '{ticker}' is unavailable.")
    hint = f" [Enter for sample ${sample_price:,.2f}]" if sample_price else ""
    while True:
        raw = input(
            f"  Enter current market price for {ticker}{hint} (or 'skip' to abort): "
        ).strip()
        if not raw and sample_price:
            return float(sample_price)
        if raw.lower() in ("skip", "q", "quit"):
            return None
        try:
            val = float(raw.replace("$", "").replace(",", ""))
            if val > 0:
                return val
            print("  Price must be greater than 0.")
        except ValueError:
            print("  Invalid number. Please enter a numeric price.")


def _browse_sp500_tickers(reference_prices: dict[str, dict[str, Any]]) -> None:
    """Search and display tickers loaded from the S&P 500 dataset."""
    if not reference_prices:
        print("  No S&P 500 ticker dataset loaded.")
        return

    sectors = sorted({info["sector"] for info in reference_prices.values() if info.get("sector")})
    print(f"\n  Loaded {len(reference_prices)} tickers across {len(sectors)} sectors.")
    if sectors:
        print("  Sectors:", ", ".join(sectors))

    query = input("  Filter by ticker, company, or sector (press Enter for top 25, or 'all'): ").strip()
    lower_q = query.lower()

    items = sorted(reference_prices.items())
    if lower_q == "all":
        matches = items
    elif lower_q:
        matches = [
            (sym, info)
            for sym, info in items
            if lower_q in sym.lower()
            or lower_q in info.get("name", "").lower()
            or lower_q in info.get("sector", "").lower()
        ]
    else:
        matches = items[:25]

    if not matches:
        print(f"  No tickers matching '{query}'.\n")
        return

    print(f"\n  Showing {len(matches)} ticker(s):")
    for sym, info in matches:
        name = info.get("name") or sym
        sector = info.get("sector") or "-"
        px = info.get("price") or info.get("sample_price")
        px_str = f" | Ref: ${px:,.2f}" if px else ""
        print(f"    {sym:<7} {name:<36} [{sector}]{px_str}")
    print()


def _enter_holdings_interactive(
    portfolio: dict[str, dict[str, float]],
    reference_prices: dict[str, dict[str, Any]],
) -> None:
    """Guide the user through entering one or more stock positions."""
    print(
        "\nEnter your stock holdings below "
        "(type 'done' when finished, or 'tickers' to search S&P 500 symbols)."
    )
    while True:
        raw_ticker = input("\nTicker symbol (e.g., AAPL) [or 'done']: ").strip()
        lower = raw_ticker.lower()
        if lower in ("done", "exit", "quit", ""):
            if not raw_ticker and not portfolio:
                print("  Enter a ticker symbol, or type 'done' to return to menu.")
                continue
            break
        if lower in ("tickers", "list", "search", "?"):
            _browse_sp500_tickers(reference_prices)
            continue

        try:
            symbol = normalize_ticker(raw_ticker)
        except ValueError as exc:
            print(f"  {exc}")
            continue

        ref_info = reference_prices.get(symbol)
        if ref_info and ref_info.get("name"):
            sector_parts = [p for p in (ref_info.get("sector"), ref_info.get("sub_industry")) if p]
            sector_info = f" ({' | '.join(sector_parts)})" if sector_parts else ""
            ref_price = ref_info.get("price") or ref_info.get("sample_price")
            hint = f" | Sample Ref Price: ${ref_price:,.2f}" if ref_price else ""
            print(f"  Selected: {symbol} - {ref_info['name']}{sector_info}{hint}")
        elif reference_prices:
            print(f"  Note: '{symbol}' is not listed in {DEFAULT_PRICE_CSV.name} (custom ticker).")

        buy_price = _prompt_positive_float(f"  Buy price per share for {symbol} ($): ")
        shares = _prompt_positive_float(f"  Number of shares for {symbol}: ")
        position = add_position(portfolio, symbol, buy_price, shares)
        print(
            f"  Recorded {symbol}: {position['shares']:g} shares @ avg ${position['buy_price']:,.2f} "
            f"(Invested: ${position['invested_capital']:,.2f})"
        )


def _evaluate_and_save(
    portfolio: dict[str, dict[str, float]],
    reference_prices: dict[str, dict[str, Any]],
    mode: str,
    output_csv: Path,
    append: bool = False,
    interactive: bool = True,
) -> dict[str, Any] | None:
    """Evaluate the portfolio, print the report, and write portfolio_summary.csv."""
    if not portfolio:
        print("\nYour portfolio is currently empty. Add at least one holding first.")
        return None

    manual_cb = _prompt_manual_price if interactive else None
    report = evaluate_portfolio(
        portfolio,
        reference_prices=reference_prices,
        mode=mode,
        manual_prompt=manual_cb,
    )
    print(format_portfolio_report(report))
    saved_path = write_portfolio_csv(report, output_path=output_csv, append=append)
    print(f"Summary automatically saved to: {saved_path}\n")
    return report


def run_interactive_cli(
    reference_prices: dict[str, dict[str, Any]],
    mode: str,
    output_csv: Path,
    append: bool = False,
) -> None:
    """Run the interactive Stock Portfolio Performance Tracker console menu."""
    portfolio: dict[str, dict[str, float]] = {}

    print("=" * 64)
    print("        STOCK PORTFOLIO PERFORMANCE TRACKER")
    print("=" * 64)
    print(f"Price Lookup Mode : {mode.upper()} (S&P 500 entries loaded: {len(reference_prices)})")
    print(f"Output CSV File   : {output_csv}")

    while True:
        print("\nMenu:")
        print("  1. Enter stock holdings (ticker, buy price, shares) & generate summary")
        print("  2. Load sample S&P 500 demo portfolio & generate summary")
        print("  3. View current holdings / recalculate & export summary")
        print("  4. Remove a holding")
        print("  5. Search S&P 500 ticker dataset")
        print("  6. Exit")

        choice = input("\nSelect an option (1-6): ").strip()
        if choice == "1":
            _enter_holdings_interactive(portfolio, reference_prices)
            if portfolio:
                try:
                    _evaluate_and_save(
                        portfolio, reference_prices, mode, output_csv, append=append, interactive=True
                    )
                except LookupError as exc:
                    print(f"\nError: {exc}")
        elif choice == "2":
            for sym, buy_px, qty in SAMPLE_DEMO_HOLDINGS:
                add_position(portfolio, sym, buy_px, qty)
            print("\nLoaded 5 sample S&P 500 positions into your portfolio.")
            try:
                _evaluate_and_save(
                    portfolio, reference_prices, mode, output_csv, append=append, interactive=True
                )
            except LookupError as exc:
                print(f"\nError: {exc}")
        elif choice == "3":
            try:
                _evaluate_and_save(
                    portfolio, reference_prices, mode, output_csv, append=append, interactive=True
                )
            except LookupError as exc:
                print(f"\nError: {exc}")
        elif choice == "4":
            if not portfolio:
                print("\nPortfolio is empty.")
                continue
            print("  Current tickers:", ", ".join(sorted(portfolio)))
            target = input("  Enter ticker to remove (or 'all' to clear): ").strip().upper()
            if target == "ALL":
                portfolio.clear()
                print("  All holdings cleared.")
            elif target in portfolio:
                del portfolio[target]
                print(f"  Removed {target}.")
            else:
                print(f"  Ticker '{target}' not found in portfolio.")
        elif choice == "5":
            _browse_sp500_tickers(reference_prices)
        elif choice in ("6", "q", "quit", "exit"):
            print("Goodbye!")
            break
        else:
            print("Invalid choice. Please select 1-6.")


def _parse_cli_holding(spec: str) -> tuple[str, float, float]:
    """Parse a CLI holding specification in the format TICKER:BUY_PRICE:SHARES."""
    parts = [part.strip() for part in spec.split(":")]
    if len(parts) != 3:
        raise argparse.ArgumentTypeError(
            f"Invalid holding '{spec}'. Expected format TICKER:BUY_PRICE:SHARES (e.g. AAPL:195:10)."
        )
    try:
        ticker = normalize_ticker(parts[0])
        buy_price = float(parts[1])
        shares = float(parts[2])
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Invalid holding '{spec}': {exc}") from exc
    if buy_price <= 0 or shares <= 0:
        raise argparse.ArgumentTypeError(f"buy_price and shares must be > 0 in '{spec}'.")
    return ticker, buy_price, shares


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Stock Portfolio Performance Tracker — compute portfolio valuation and log to CSV."
    )
    parser.add_argument(
        "--prices-csv",
        type=Path,
        default=DEFAULT_PRICE_CSV,
        help="Path to S&P 500 ticker dataset CSV (default: sp500_tickers.csv).",
    )
    parser.add_argument(
        "--fallback-prices-csv",
        type=Path,
        default=DEFAULT_SAMPLE_PRICES_CSV,
        help="Optional fallback CSV with sample prices for offline use (default: sample_prices.csv).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_CSV,
        help="Path to output CSV file (default: portfolio_summary.csv).",
    )
    parser.add_argument(
        "--source",
        choices=("auto", "csv", "live"),
        default="auto",
        help="Price lookup strategy: auto (live with CSV fallback), csv (offline), or live.",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Shortcut for --source csv (disable network price lookups).",
    )
    parser.add_argument(
        "--append",
        action="store_true",
        help="Append results to the output CSV instead of overwriting.",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run immediately with a built-in sample portfolio and generate portfolio_summary.csv.",
    )
    parser.add_argument(
        "--holding",
        action="append",
        type=_parse_cli_holding,
        metavar="TICKER:BUY_PRICE:SHARES",
        help="Add a holding non-interactively (repeatable, e.g. --holding AAPL:195:10).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Program entry point."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    mode = "csv" if args.offline else args.source
    reference_prices = load_reference_prices(
        args.prices_csv,
        fallback_prices_csv=args.fallback_prices_csv,
    )

    if args.demo or args.holding:
        portfolio: dict[str, dict[str, float]] = {}
        entries = list(SAMPLE_DEMO_HOLDINGS) if args.demo else []
        if args.holding:
            entries.extend(args.holding)
        for ticker, buy_price, shares in entries:
            add_position(portfolio, ticker, buy_price, shares)
        try:
            _evaluate_and_save(
                portfolio,
                reference_prices=reference_prices,
                mode=mode,
                output_csv=args.output,
                append=args.append,
                interactive=False,
            )
            return 0
        except LookupError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    try:
        run_interactive_cli(
            reference_prices=reference_prices,
            mode=mode,
            output_csv=args.output,
            append=args.append,
        )
    except (KeyboardInterrupt, EOFError):
        print("\nSession ended.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
