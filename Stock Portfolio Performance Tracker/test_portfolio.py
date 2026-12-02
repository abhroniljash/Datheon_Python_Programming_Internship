"""Unit tests for the Stock Portfolio Performance Tracker."""

from __future__ import annotations

import csv
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import portfolio as pf


class PortfolioTests(unittest.TestCase):
    """Test suite for portfolio calculations, price lookups, CLI, and CSV persistence."""

    def setUp(self) -> None:
        self.sample_refs = {
            "AAPL": {
                "price": 234.50,
                "sample_price": 234.50,
                "name": "Apple Inc.",
                "sector": "Information Technology",
                "sub_industry": "Technology Hardware, Storage & Peripherals",
            },
            "MSFT": {
                "price": 428.75,
                "sample_price": 428.75,
                "name": "Microsoft",
                "sector": "Information Technology",
                "sub_industry": "Systems Software",
            },
            "INTC": {
                "price": 24.15,
                "sample_price": 24.15,
                "name": "Intel",
                "sector": "Information Technology",
                "sub_industry": "Semiconductors",
            },
            "BRK.B": {
                "price": None,
                "sample_price": 472.60,
                "name": "Berkshire Hathaway",
                "sector": "Financials",
                "sub_industry": "Multi-Sector Holdings",
            },
        }

    def test_add_position_single_and_weighted_average(self) -> None:
        holdings: dict[str, dict[str, float]] = {}
        pf.add_position(holdings, " aapl ", 100.0, 10.0)
        self.assertIn("AAPL", holdings)
        self.assertEqual(holdings["AAPL"]["shares"], 10.0)
        self.assertEqual(holdings["AAPL"]["buy_price"], 100.0)
        self.assertEqual(holdings["AAPL"]["invested_capital"], 1000.0)

        # Add second lot of AAPL: 10 shares @ 200 -> avg buy price = 150
        pf.add_position(holdings, "AAPL", 200.0, 10.0)
        self.assertEqual(holdings["AAPL"]["shares"], 20.0)
        self.assertAlmostEqual(holdings["AAPL"]["buy_price"], 150.0)
        self.assertAlmostEqual(holdings["AAPL"]["invested_capital"], 3000.0)

    def test_add_position_validation(self) -> None:
        holdings: dict[str, dict[str, float]] = {}
        with self.assertRaises(ValueError):
            pf.add_position(holdings, "", 100.0, 5.0)
        with self.assertRaises(ValueError):
            pf.add_position(holdings, "AAPL", 0.0, 5.0)
        with self.assertRaises(ValueError):
            pf.add_position(holdings, "AAPL", 100.0, -2.0)
        with self.assertRaises(ValueError):
            pf.add_position(holdings, "BAD TICKER!", 100.0, 2.0)

    def test_load_reference_prices_full_sp500_csv_with_fallback(self) -> None:
        refs = pf.load_reference_prices(
            pf.DEFAULT_PRICE_CSV,
            fallback_prices_csv=pf.DEFAULT_SAMPLE_PRICES_CSV,
        )
        self.assertGreaterEqual(len(refs), 500)
        self.assertIn("AAPL", refs)
        self.assertEqual(refs["AAPL"]["name"], "Apple Inc.")
        self.assertEqual(refs["AAPL"]["sector"], "Information Technology")
        self.assertIsNone(refs["AAPL"]["price"])
        self.assertGreater(refs["AAPL"]["sample_price"], 0)
        self.assertIn("BRK.B", refs)
        self.assertIn("ZTS", refs)

    def test_load_reference_prices_flexible_headers(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_file = Path(tmpdir) / "custom_sp500.csv"
            csv_file.write_text(
                "Ticker,Company,Price\nNVDA,NVIDIA Corp,$140.50\nBRK.B,Berkshire,$470.00\n",
                encoding="utf-8",
            )
            refs = pf.load_reference_prices(csv_file)
            self.assertEqual(refs["NVDA"]["price"], 140.50)
            self.assertEqual(refs["BRK.B"]["price"], 470.00)

    def test_resolve_price_live_yahoo_stooq_and_csv_fallback(self) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "chart": {"result": [{"meta": {"regularMarketPrice": 250.25}}]}
        }

        with patch.object(pf, "yf", None), patch.object(pf, "requests") as mock_requests:
            mock_requests.get.return_value = mock_response
            price, source, name, sector = pf.resolve_current_price(
                "BRK.B", self.sample_refs, mode="auto"
            )
            self.assertEqual(price, 250.25)
            self.assertEqual(source, "LIVE (requests)")
            self.assertEqual(name, "Berkshire Hathaway")
            self.assertEqual(sector, "Financials")
            called_url = mock_requests.get.call_args[0][0]
            self.assertIn("BRK-B", called_url)

        # Network error in auto mode falls back cleanly to CSV
        with patch.object(pf, "yf", None), patch.object(pf, "requests") as mock_requests:
            mock_requests.get.side_effect = RuntimeError("Network down")
            price, source, _, _ = pf.resolve_current_price("AAPL", self.sample_refs, mode="auto")
            self.assertEqual(price, 234.50)
            self.assertEqual(source, "CSV")

    def test_resolve_price_stooq_backup_when_yahoo_fails(self) -> None:
        yahoo_fail = MagicMock()
        yahoo_fail.status_code = 429
        stooq_ok = MagicMock()
        stooq_ok.status_code = 200
        stooq_ok.text = "Symbol,Date,Time,Open,High,Low,Close,Volume\nAAPL.US,2026-12-01,22:00:00,230,236,229,235.10,1000\n"

        with patch.object(pf, "yf", None), patch.object(pf, "requests") as mock_requests:
            mock_requests.get.side_effect = [yahoo_fail, yahoo_fail, stooq_ok]
            price, source, _, _ = pf.resolve_current_price("AAPL", self.sample_refs, mode="live")
            self.assertEqual(price, 235.10)
            self.assertEqual(source, "LIVE (stooq)")

    def test_resolve_price_manual_fallback_and_missing_error(self) -> None:
        price, source, name, sector = pf.resolve_current_price(
            "CUSTOM",
            self.sample_refs,
            mode="csv",
            manual_prompt=lambda sym, _sample: 99.5 if sym == "CUSTOM" else None,
        )
        self.assertEqual(price, 99.5)
        self.assertEqual(source, "MANUAL")
        self.assertEqual(name, "CUSTOM")
        self.assertEqual(sector, "N/A")

        with self.assertRaises(LookupError):
            pf.resolve_current_price("UNKNOWN", self.sample_refs, mode="csv")

    def test_evaluate_portfolio_gains_losses_and_totals(self) -> None:
        holdings: dict[str, dict[str, float]] = {}
        pf.add_position(holdings, "AAPL", 200.0, 10.0)   # invested 2000, current 234.50 -> +345 (+17.25%)
        pf.add_position(holdings, "INTC", 30.0, 100.0)   # invested 3000, current 24.15 -> -585 (-19.50%)

        report = pf.evaluate_portfolio(
            holdings,
            reference_prices=self.sample_refs,
            mode="csv",
            timestamp="2026-12-02 15:00:00",
        )

        self.assertEqual(len(report["holdings"]), 2)
        self.assertAlmostEqual(report["total_invested"], 5000.0)
        self.assertAlmostEqual(report["total_market_value"], 2345.0 + 2415.0)
        self.assertAlmostEqual(report["total_gain_loss_amount"], -240.0)
        self.assertAlmostEqual(report["total_gain_loss_percent"], (-240.0 / 5000.0) * 100.0)

        formatted = pf.format_portfolio_report(report, use_color=False)
        self.assertIn("AAPL", formatted)
        self.assertIn("INTC", formatted)
        self.assertIn("Total Invested Capital : $5,000.00", formatted)
        self.assertIn("Current Market Value   : $4,760.00", formatted)

    def test_write_portfolio_csv_overwrite_and_append(self) -> None:
        holdings: dict[str, dict[str, float]] = {}
        pf.add_position(holdings, "AAPL", 200.0, 5.0)
        report = pf.evaluate_portfolio(
            holdings,
            reference_prices=self.sample_refs,
            mode="csv",
            timestamp="2026-12-02 15:00:00",
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = Path(tmpdir) / "portfolio_summary.csv"
            pf.write_portfolio_csv(report, output_path=out_path, append=False)

            with out_path.open("r", newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["Ticker"], "AAPL")
            self.assertEqual(rows[0]["Sector"], "Information Technology")
            self.assertEqual(rows[0]["Invested_Capital"], "1000.00")
            self.assertEqual(rows[0]["Market_Value"], "1172.50")
            self.assertEqual(rows[0]["Gain_Loss_Percent"], "17.25%")
            self.assertEqual(rows[1]["Ticker"], "PORTFOLIO_TOTAL")

            # Append a second snapshot without duplicating headers
            pf.write_portfolio_csv(report, output_path=out_path, append=True)
            with out_path.open("r", newline="", encoding="utf-8") as handle:
                rows_after = list(csv.DictReader(handle))
            self.assertEqual(len(rows_after), 4)

    def test_cli_non_interactive_holding_and_demo(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = Path(tmpdir) / "summary.csv"
            stdout = io.StringIO()
            with patch("sys.stdout", stdout):
                exit_code = pf.main(
                    [
                        "--offline",
                        "--holding",
                        "AAPL:200:5",
                        "--holding",
                        "MSFT:400:2",
                        "--output",
                        str(out_path),
                    ]
                )
            self.assertEqual(exit_code, 0)
            self.assertTrue(out_path.exists())
            output_text = stdout.getvalue()
            self.assertIn("AAPL", output_text)
            self.assertIn("MSFT", output_text)

    def test_interactive_flow_supports_ticker_d(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = Path(tmpdir) / "interactive_summary.csv"
            refs = {
                "D": {
                    "price": 56.00,
                    "sample_price": 56.00,
                    "name": "Dominion Energy",
                    "sector": "Utilities",
                    "sub_industry": "Multi-Utilities",
                }
            }
            user_inputs = iter(["1", "D", "50", "10", "done", "6"])
            stdout = io.StringIO()
            with patch("builtins.input", side_effect=user_inputs), patch("sys.stdout", stdout):
                pf.run_interactive_cli(refs, mode="csv", output_csv=out_path)

            self.assertTrue(out_path.exists())
            with out_path.open("r", newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(rows[0]["Ticker"], "D")
            self.assertEqual(rows[0]["Sector"], "Utilities")
            self.assertEqual(rows[0]["Market_Value"], "560.00")


if __name__ == "__main__":
    unittest.main()
