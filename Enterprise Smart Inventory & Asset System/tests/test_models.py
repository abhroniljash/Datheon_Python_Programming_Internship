"""Unit tests covering OOP architecture, encapsulation, polymorphism, and dunders."""

from __future__ import annotations

from datetime import date, datetime, timedelta
import math
import unittest

from models import (
    AuditableMixin,
    Book,
    CheckoutError,
    DigitalMedia,
    Item,
    LibraryItem,
    Magazine,
    ReturnError,
    ValidationError,
    item_from_dict,
)


class TestAbstractionAndInheritance(unittest.TestCase):
    """Verify ABC constraints, inheritance hierarchy, and MRO."""

    def test_abstract_base_cannot_be_instantiated(self) -> None:
        self.assertIs(Item, LibraryItem)
        with self.assertRaises(TypeError):
            LibraryItem("ID-1", "Abstract", 10.0)  # type: ignore[abstract]
        with self.assertRaises(TypeError):
            Item("ID-1", "Abstract", 10.0)  # type: ignore[abstract]

    def test_incomplete_subclass_rejected(self) -> None:
        class IncompleteItem(LibraryItem):
            def calculate_fee(self, as_of=None) -> float:
                return 0.0

        with self.assertRaises(TypeError):
            IncompleteItem("INC-1", "Missing methods", 15.0)  # type: ignore[abstract]

    def test_inheritance_and_cooperative_mixin_mro(self) -> None:
        book = Book("BK-1", "Clean Code", 40.0, "Robert Martin", 464)
        magazine = Magazine("MG-1", "Byte", 10.0, 5, "TechPub", 60)
        media = DigitalMedia("DM-1", "Python Course", 99.0, "mp4", 500.0, 120)

        for asset in (book, magazine, media):
            self.assertIsInstance(asset, LibraryItem)
            self.assertIsInstance(asset, Item)
            self.assertIsInstance(asset, AuditableMixin)

        self.assertTrue(issubclass(Book, LibraryItem))
        self.assertTrue(issubclass(Magazine, Item))
        self.assertTrue(issubclass(DigitalMedia, LibraryItem))

    def test_instance_mutable_state_isolation(self) -> None:
        """Tutorial 9.3.5: Separate instances must never share mutable state."""
        book1 = Book("BK-1", "Alpha", 20.0, "Author A", 100)
        book2 = Book("BK-2", "Beta", 30.0, "Author B", 200)

        book1.checkout("Alice", borrow_date="2026-12-01")
        self.assertTrue(book1.is_borrowed)
        self.assertFalse(book2.is_borrowed)
        self.assertIsNone(book2.borrow_date)
        self.assertGreater(len(book1.lifecycle_events), len(book2.lifecycle_events))


class TestEncapsulationAndValidation(unittest.TestCase):
    """Verify private name mangling, @property getters/setters, and validation."""

    def test_name_mangling_backing_attributes(self) -> None:
        book = Book("BK-1", "Refactoring", 50.0, "Martin Fowler", 448)
        self.assertEqual(book._LibraryItem__price, 50.0)  # type: ignore[attr-defined]
        self.assertIsNone(book._LibraryItem__borrow_date)  # type: ignore[attr-defined]
        with self.assertRaises(AttributeError):
            book.item_id = "NEW-ID"  # type: ignore[misc]

    def test_price_validation(self) -> None:
        book = Book("BK-1", "Refactoring", 50.0, "Martin Fowler", 448)
        book.price = 42.556
        self.assertEqual(book.price, 42.56)

        for bad_price in (-1.0, -0.01, True, "50", math.nan, math.inf):
            with self.subTest(bad_price=bad_price):
                with self.assertRaises(ValidationError):
                    book.price = bad_price  # type: ignore[assignment]

    def test_borrow_date_validation_and_normalization(self) -> None:
        mag = Magazine("MG-1", "Communications", 15.0, 12, "ACM", 80)
        mag.borrow_date = "2026-11-15"
        self.assertEqual(mag.borrow_date, date(2026, 11, 15))
        self.assertTrue(mag.is_borrowed)

        mag.borrow_date = datetime(2026, 11, 20, 15, 45)
        self.assertEqual(mag.borrow_date, date(2026, 11, 20))

        mag.borrower = "Bob"
        mag.borrow_date = None
        self.assertFalse(mag.is_borrowed)
        self.assertIsNone(mag.borrower)

        for bad_date in ("15-11-2026", "not-a-date", 20261115, True):
            with self.subTest(bad_date=bad_date):
                with self.assertRaises(ValidationError):
                    mag.borrow_date = bad_date  # type: ignore[assignment]

    def test_subclass_property_validation(self) -> None:
        with self.assertRaises(ValidationError):
            Book("BK-1", "Bad Pages", 10.0, "Author", 0)
        with self.assertRaises(ValidationError):
            Book("BK-1", "  ", 10.0, "Author", 100)
        with self.assertRaises(ValidationError):
            Magazine("MG-1", "Bad Issue", 10.0, 0, "Pub", 50)
        with self.assertRaises(ValidationError):
            DigitalMedia("DM-1", "Tiny", 10.0, "pdf", 0.0)
        with self.assertRaises(ValidationError):
            DigitalMedia("DM-1", "Negative Duration", 10.0, "mp4", 10.0, duration_minutes=-5)


class TestPolymorphismAndDunders(unittest.TestCase):
    """Verify polymorphic behavior and __str__, __repr__, __len__, __eq__."""

    def test_polymorphic_fee_calculation(self) -> None:
        borrow_day = date(2026, 11, 1)
        check_day = borrow_day + timedelta(days=17)

        book = Book("BK-1", "Algorithms", 80.0, "Sedgewick", 955)
        magazine = Magazine("MG-1", "Tech Review", 12.0, 3, "MIT", 64)
        media = DigitalMedia("DM-1", "ML Ops Video", 120.0, "mp4", 1200.0, 300)

        for item in (book, magazine, media):
            item.checkout("Engineer", borrow_date=borrow_day)

        # Book: 14d limit -> 3 overdue days * $1.50 = $4.50
        self.assertEqual(book.calculate_fee(as_of=check_day), 4.50)
        # Magazine: 7d limit -> 10 overdue days * $2.00 = $20.00
        self.assertEqual(magazine.calculate_fee(as_of=check_day), 20.00)
        # DigitalMedia: 10d limit -> $1.99 base + 7 overdue days * $2.50 = $19.49
        self.assertEqual(media.calculate_fee(as_of=check_day), 19.49)

    def test_dunder_methods(self) -> None:
        book_a = Book("ID-1", "Title A", 25.0, "Author A", 320, isbn="1111")
        book_a_copy = Book("ID-1", "Title Different", 99.0, "Other", 100, isbn="2222")
        book_b = Book("ID-2", "Title A", 25.0, "Author A", 320, isbn="1111")
        mag_same_id = Magazine("ID-1", "Mag", 10.0, 1, "Pub", 50)
        static_media = DigitalMedia("DM-2", "Spec PDF", 15.0, "pdf", 18.7, duration_minutes=0)
        video_media = DigitalMedia("DM-3", "Talk", 45.0, "mp4", 400.0, duration_minutes=95)

        self.assertEqual(len(book_a), 320)
        self.assertEqual(len(mag_same_id), 50)
        self.assertEqual(len(static_media), 19)
        self.assertEqual(len(video_media), 95)

        self.assertEqual(book_a, book_a_copy)
        self.assertEqual(hash(book_a), hash(book_a_copy))
        self.assertNotEqual(book_a, book_b)
        self.assertNotEqual(book_a, mag_same_id)
        self.assertNotEqual(book_a, "ID-1")

        self.assertIn("[Book | ID-1]", str(book_a))
        self.assertIn("Title A", str(book_a))
        self.assertTrue(repr(book_a).startswith("Book(item_id='ID-1'"))
        self.assertIn("Author A", book_a.display_metadata())
        self.assertIn("MIT" if False else "Pub", mag_same_id.display_metadata())
        self.assertIn("PDF", static_media.display_metadata())

    def test_checkout_and_return_error_guards(self) -> None:
        book = Book("BK-1", "Test Book", 30.0, "Writer", 150)
        with self.assertRaises(ReturnError):
            book.mark_returned()

        book.checkout("Alice", borrow_date="2026-12-01")
        with self.assertRaises(CheckoutError):
            book.checkout("Bob", borrow_date="2026-12-02")

        with self.assertRaises(ReturnError):
            book.mark_returned(return_date="2026-11-30")

    def test_dict_roundtrip_polymorphism(self) -> None:
        assets = [
            Book("B1", "Book One", 22.5, "Jane", 210, "978-0", "Tech"),
            Magazine("M1", "Mag One", 9.99, 7, "Press", 48, "Dec 2026"),
            DigitalMedia("D1", "Audio", 19.99, "mp3", 85.4, 65, "KEY-1"),
        ]
        for original in assets:
            rebuilt = item_from_dict(original.to_dict())
            self.assertIs(type(rebuilt), type(original))
            self.assertEqual(rebuilt, original)
            self.assertEqual(rebuilt.to_dict(), original.to_dict())

        with self.assertRaises(ValidationError):
            item_from_dict({"type": "UnknownType"})
        with self.assertRaises(ValidationError):
            item_from_dict({"type": "Book", "item_id": "B2"})


if __name__ == "__main__":
    unittest.main()
