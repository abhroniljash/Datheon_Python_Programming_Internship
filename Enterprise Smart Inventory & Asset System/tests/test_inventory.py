"""Unit tests for Manager operations, iterators, audit reports, and JSON persistence."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
import tempfile
import unittest

from inventory import InventoryManager, Manager
from models import (
    Book,
    CheckoutError,
    DigitalMedia,
    DuplicateItemError,
    ItemNotFoundError,
    Magazine,
    ReturnError,
    ValidationError,
)


class TestInventoryManager(unittest.TestCase):
    """Verify Manager lifecycle, container protocol, generators, and reporting."""

    def setUp(self) -> None:
        self.today = date(2026, 12, 5)
        self.manager = Manager("Test Enterprise Hub")
        self.book = Book("BK-001", "Effective Python", 49.99, "Brett Slatkin", 480)
        self.magazine = Magazine("MG-001", "Python Weekly", 14.00, 12, "PSF", 64)
        self.media = DigitalMedia("DM-001", "Kubernetes Lab", 99.00, "mp4", 1500.0, 240)
        for item in (self.book, self.magazine, self.media):
            self.manager.add_item(item, actor="Test Setup")

    def test_alias_and_instance_isolation(self) -> None:
        self.assertIs(InventoryManager, Manager)
        other = Manager("Second Org")
        self.assertEqual(len(other), 0)
        self.assertEqual(len(self.manager), 3)
        self.assertNotEqual(self.manager, other)

    def test_duplicate_and_missing_item_errors(self) -> None:
        with self.assertRaises(DuplicateItemError):
            self.manager.add_item(Book("BK-001", "Dup", 10.0, "Someone", 100))

        with self.assertRaises(ItemNotFoundError):
            self.manager.get_item("MISSING-999")

    def test_cannot_remove_borrowed_item(self) -> None:
        self.manager.checkout_item("BK-001", "Alice", borrow_date=self.today)
        with self.assertRaises(CheckoutError):
            self.manager.remove_item("BK-001")

        self.manager.return_item("BK-001", return_date=self.today)
        removed = self.manager.remove_item("BK-001", actor="Admin")
        self.assertEqual(removed, self.book)
        self.assertNotIn("BK-001", self.manager)

    def test_checkout_return_and_fee_calculations(self) -> None:
        due = self.manager.checkout_item(
            "BK-001", "Alice", borrow_date=self.today - timedelta(days=16)
        )
        self.assertEqual(due, self.today - timedelta(days=2))
        self.manager.checkout_item(
            "DM-001", "Bob", borrow_date=self.today - timedelta(days=12)
        )

        # BK-001: 2 days overdue * $1.50 = $3.00
        # DM-001: $1.99 base + 2 days overdue * $2.50 = $6.99
        self.assertEqual(self.manager.calculate_total_accrued_fees(as_of=self.today), 9.99)

        fee = self.manager.return_item("BK-001", return_date=self.today)
        self.assertEqual(fee, 3.00)
        self.assertEqual(self.manager.calculate_collected_fees(), 3.00)
        self.assertEqual(self.manager.calculate_total_accrued_fees(as_of=self.today), 6.99)

        with self.assertRaises(ReturnError):
            self.manager.return_item("BK-001", return_date=self.today)

    def test_container_protocol_and_generators(self) -> None:
        self.assertEqual(len(self.manager), 3)
        self.assertIn("BK-001", self.manager)
        self.assertIn(self.book, self.manager)
        self.assertNotIn("NOPE", self.manager)
        self.assertEqual(self.manager["MG-001"], self.magazine)
        self.assertEqual(list(self.manager), [self.book, self.magazine, self.media])

        self.manager.checkout_item(
            "MG-001", "Carol", borrow_date=self.today - timedelta(days=9)
        )
        self.assertEqual(
            [item.item_id for item in self.manager.iter_available()],
            ["BK-001", "DM-001"],
        )
        self.assertEqual(
            [item.item_id for item in self.manager.iter_borrowed()],
            ["MG-001"],
        )
        self.assertEqual(
            [item.item_id for item in self.manager.iter_overdue(as_of=self.today)],
            ["MG-001"],
        )
        self.assertEqual(list(self.manager.iter_by_type(DigitalMedia)), [self.media])

        with self.assertRaises(ValidationError):
            list(self.manager.iter_by_type(str))  # type: ignore[arg-type]

        matches = self.manager.search_items("slatkin")
        self.assertEqual(matches, [self.book])

    def test_price_update_and_valuations(self) -> None:
        self.assertEqual(self.manager.total_asset_value, 162.99)
        self.manager.update_item_price("BK-001", 59.99, actor="Auditor")
        self.assertEqual(self.manager.total_asset_value, 172.99)
        self.assertEqual(self.manager.audit_logs[-1].action, "PRICE_UPDATED")

    def test_tabular_reports_generation(self) -> None:
        self.manager.checkout_item(
            "DM-001", "DevOps Team", borrow_date=self.today - timedelta(days=13)
        )
        audit_report = self.manager.generate_audit_report(as_of=self.today)
        summary_report = self.manager.generate_summary_report(as_of=self.today)

        self.assertIn("ENTERPRISE SMART INVENTORY & ASSET AUDIT REPORT", audit_report)
        self.assertIn("BK-001", audit_report)
        self.assertIn("OVERDUE (3d)", audit_report)
        self.assertIn("$9.49", audit_report)
        self.assertIn("Recent Audit Trail", audit_report)
        self.assertIn("CATEGORY SUMMARY", summary_report)
        self.assertIn("DigitalMedia", summary_report)

    def test_json_persistence_roundtrip_and_sample_catalog(self) -> None:
        self.manager.checkout_item("BK-001", "Alice", borrow_date=self.today)
        with tempfile.TemporaryDirectory() as tmp_dir:
            json_path = Path(tmp_dir) / "catalog.json"
            self.manager.save_to_json(json_path)
            loaded = Manager.load_from_json(json_path)

            self.assertEqual(loaded, self.manager)
            self.assertEqual(len(loaded.audit_logs), len(self.manager.audit_logs))
            self.assertIsInstance(loaded["BK-001"], Book)
            self.assertIsInstance(loaded["MG-001"], Magazine)
            self.assertIsInstance(loaded["DM-001"], DigitalMedia)
            self.assertEqual(loaded["BK-001"].borrower, "Alice")

        sample_path = Path(__file__).resolve().parent.parent / "data" / "sample_inventory.json"
        sample_manager = Manager.load_from_json(sample_path)
        self.assertGreaterEqual(len(sample_manager), 6)


if __name__ == "__main__":
    unittest.main()
