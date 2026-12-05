"""Interactive CLI and OOP showcase entry point for the Enterprise Smart Inventory System.

Run interactive mode:
    python main.py

Run automated non-interactive OOP & audit showcase:
    python main.py --demo
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from datetime import date, timedelta
import math
from pathlib import Path
import sys
from typing import ClassVar

from inventory import Manager
from models import (
    Book,
    DigitalMedia,
    InventoryError,
    Item,
    LibraryItem,
    Magazine,
    ValidationError,
)

__all__ = ["InventoryCLI", "run_oop_demo", "main"]

DEFAULT_SAMPLE_PATH = Path(__file__).resolve().parent / "data" / "sample_inventory.json"
DEFAULT_RUNTIME_PATH = Path(__file__).resolve().parent / "data" / "inventory.json"


class InventoryCLI:
    """Menu-driven terminal interface wrapping a ``Manager`` instance."""

    MENU_HEADER: ClassVar[str] = "ENTERPRISE SMART INVENTORY & ASSET SYSTEM"

    def __init__(self, manager: Manager, save_path: Path = DEFAULT_RUNTIME_PATH) -> None:
        self._manager: Manager = manager
        self._save_path: Path = save_path
        self._dirty: bool = False

    # --- Input Helpers ---

    @staticmethod
    def _prompt_text(label: str, *, default: str | None = None, required: bool = True) -> str:
        suffix = f" [{default}]" if default is not None else ""
        while True:
            raw = input(f"{label}{suffix}: ").strip()
            if not raw and default is not None:
                return default
            if raw or not required:
                return raw
            print("  [!] Value cannot be empty. Please try again.")

    @staticmethod
    def _prompt_int(label: str, *, minimum: int = 1, default: int | None = None) -> int:
        suffix = f" [{default}]" if default is not None else ""
        while True:
            raw = input(f"{label}{suffix}: ").strip()
            if not raw and default is not None:
                return default
            try:
                value = int(raw)
                if value < minimum:
                    print(f"  [!] Must be at least {minimum}.")
                    continue
                return value
            except ValueError:
                print("  [!] Please enter a valid whole number.")

    @staticmethod
    def _prompt_float(label: str, *, minimum: float = 0.0) -> float:
        while True:
            raw = input(f"{label}: ").strip()
            try:
                value = float(raw)
                if not math.isfinite(value):
                    print("  [!] Please enter a finite number.")
                    continue
                if value < minimum:
                    print(f"  [!] Must be at least {minimum}.")
                    continue
                return value
            except ValueError:
                print("  [!] Please enter a valid number.")

    @staticmethod
    def _prompt_optional_date(label: str) -> date | None:
        while True:
            raw = input(f"{label} (YYYY-MM-DD, Enter for today): ").strip()
            if not raw:
                return None
            try:
                return date.fromisoformat(raw)
            except ValueError:
                print("  [!] Invalid date format. Expected YYYY-MM-DD.")

    # --- Asset Creation Builders ---

    def _build_book(self, item_id: str, title: str, price: float) -> Book:
        author = self._prompt_text("Author")
        pages = self._prompt_int("Page count", minimum=1)
        isbn = self._prompt_text("ISBN", default="N/A")
        genre = self._prompt_text("Genre", default="General")
        return Book(
            item_id=item_id,
            title=title,
            price=price,
            author=author,
            page_count=pages,
            isbn=isbn,
            genre=genre,
        )

    def _build_magazine(self, item_id: str, title: str, price: float) -> Magazine:
        issue_number = self._prompt_int("Issue number", minimum=1)
        publisher = self._prompt_text("Publisher")
        pages = self._prompt_int("Page count", minimum=1)
        period = self._prompt_text("Publication period", default="Current")
        return Magazine(
            item_id=item_id,
            title=title,
            price=price,
            issue_number=issue_number,
            publisher=publisher,
            page_count=pages,
            publication_period=period,
        )

    def _build_digital_media(self, item_id: str, title: str, price: float) -> DigitalMedia:
        media_format = self._prompt_text("Format (e.g., PDF, EPUB, MP4, ISO)")
        size_mb = self._prompt_float("File size (MB)", minimum=0.01)
        duration = self._prompt_int("Duration in minutes (0 for static files)", minimum=0, default=0)
        license_key = self._prompt_text("License key", default="ENTERPRISE-STD")
        return DigitalMedia(
            item_id=item_id,
            title=title,
            price=price,
            media_format=media_format,
            file_size_mb=size_mb,
            duration_minutes=duration,
            license_key=license_key,
        )

    # --- Menu Actions ---

    def action_view_audit_report(self) -> None:
        print()
        print(self._manager.generate_audit_report())

    def action_view_summary(self) -> None:
        print()
        print(self._manager.generate_summary_report())
        overdue = list(self._manager.iter_overdue())
        if overdue:
            print("\nOverdue Assets:")
            for item in overdue:
                print(
                    f"  - {item.item_id}: {item.title} | Borrower: {item.borrower} | "
                    f"Due: {item.due_date} | Fee: ${item.calculate_fee():.2f}"
                )

    def action_inspect_item(self) -> None:
        item_id = self._prompt_text("Enter Item ID to inspect")
        item = self._manager.get_item(item_id)
        print("\n" + "-" * 48)
        print(item.display_metadata())
        print(f"Length/Size: {item.length_label}")
        print(f"Repr       : {item!r}")
        print("-" * 48)

    def action_register_item(self) -> None:
        builders: dict[str, Callable[[str, str, float], LibraryItem]] = {
            "1": self._build_book,
            "2": self._build_magazine,
            "3": self._build_digital_media,
        }
        print("\nSelect Asset Type: [1] Book  [2] Magazine  [3] DigitalMedia")
        choice = self._prompt_text("Choice")
        if choice not in builders:
            print("  [!] Unknown asset type selection.")
            return

        item_id = self._prompt_text("Item ID (e.g., BK-010)")
        title = self._prompt_text("Title")
        price = self._prompt_float("Price ($)", minimum=0.0)
        actor = self._prompt_text("Registered by", default="CLI User")

        asset = builders[choice](item_id, title, price)
        self._manager.add_item(asset, actor=actor)
        self._dirty = True
        print(f"  [OK] Added: {asset}")

    def action_checkout_item(self) -> None:
        item_id = self._prompt_text("Item ID to check out")
        borrower = self._prompt_text("Borrower full name")
        borrow_date = self._prompt_optional_date("Checkout date")
        due = self._manager.checkout_item(item_id, borrower=borrower, borrow_date=borrow_date)
        self._dirty = True
        print(f"  [OK] Checked out '{item_id}' to {borrower}. Due back: {due.isoformat()}")

    def action_return_item(self) -> None:
        item_id = self._prompt_text("Item ID to return")
        return_date = self._prompt_optional_date("Return date")
        fee = self._manager.return_item(item_id, return_date=return_date)
        self._dirty = True
        print(f"  [OK] Returned '{item_id}'. Total fee charged: ${fee:.2f}")

    def action_search_and_filter(self) -> None:
        print(
            "\nFilter Mode: [1] Keyword Search  [2] Available  [3] Borrowed  "
            "[4] Overdue  [5] Books  [6] Magazines  [7] DigitalMedia"
        )
        mode = self._prompt_text("Choice")
        results: list[LibraryItem]
        if mode == "1":
            query = self._prompt_text("Search keyword")
            results = self._manager.search_items(query)
        elif mode == "2":
            results = list(self._manager.iter_available())
        elif mode == "3":
            results = list(self._manager.iter_borrowed())
        elif mode == "4":
            results = list(self._manager.iter_overdue())
        elif mode == "5":
            results = list(self._manager.iter_by_type(Book))
        elif mode == "6":
            results = list(self._manager.iter_by_type(Magazine))
        elif mode == "7":
            results = list(self._manager.iter_by_type(DigitalMedia))
        else:
            print("  [!] Invalid filter selection.")
            return

        if not results:
            print("  No matching assets found.")
            return
        print(f"\nFound {len(results)} asset(s):")
        for item in results:
            print(f"  * {item}")

    def action_update_or_retire(self) -> None:
        print("\nManage Asset: [1] Update Valuation Price  [2] Retire/Remove Asset")
        mode = self._prompt_text("Choice")
        item_id = self._prompt_text("Target Item ID")
        if mode == "1":
            new_price = self._prompt_float("New valuation price ($)", minimum=0.0)
            actor = self._prompt_text("Updated by", default="CLI Admin")
            updated = self._manager.update_item_price(item_id, new_price, actor=actor)
            self._dirty = True
            print(f"  [OK] Updated '{item_id}' price to ${updated:.2f}")
        elif mode == "2":
            actor = self._prompt_text("Retired by", default="CLI Admin")
            removed = self._manager.remove_item(item_id, actor=actor)
            self._dirty = True
            print(f"  [OK] Removed '{removed.item_id}' ({removed.title}) from inventory.")
        else:
            print("  [!] Invalid selection.")

    def action_save(self) -> None:
        saved = self._manager.save_to_json(self._save_path)
        self._dirty = False
        print(f"  [OK] Saved catalog and audit trail to: {saved}")

    # --- Main Loop ---

    def run(self) -> None:
        """Start the interactive terminal menu loop."""
        dispatch: dict[str, Callable[[], None]] = {
            "1": self.action_view_audit_report,
            "2": self.action_view_summary,
            "3": self.action_inspect_item,
            "4": self.action_register_item,
            "5": self.action_checkout_item,
            "6": self.action_return_item,
            "7": self.action_search_and_filter,
            "8": self.action_update_or_retire,
            "9": self.action_save,
        }

        print(f"\n=== {self.MENU_HEADER} ===")
        print(f"Loaded: {self._manager}")
        print(f"Active storage target: {self._save_path}")

        while True:
            print(
                "\n"
                "  [1] View Full Tabular Audit Report\n"
                "  [2] View Category Summary & Overdue Items\n"
                "  [3] Inspect Asset Metadata\n"
                "  [4] Register New Asset\n"
                "  [5] Check Out Asset\n"
                "  [6] Return Asset\n"
                "  [7] Search / Filter Catalog\n"
                "  [8] Update Price / Retire Asset\n"
                "  [9] Save Inventory to JSON\n"
                "  [0] Exit"
            )
            choice = input("Select an option: ").strip()
            if choice == "0":
                if self._dirty:
                    confirm = input("You have unsaved changes. Save before exiting? [Y/n]: ").strip().lower()
                    if confirm in ("", "y", "yes"):
                        self.action_save()
                print("Goodbye.")
                return
            handler = dispatch.get(choice)
            if handler is None:
                print("  [!] Unknown option. Choose 0-9.")
                continue
            try:
                handler()
            except InventoryError as exc:
                print(f"  [ERROR] {exc}")


def run_oop_demo() -> None:
    """Non-interactive end-to-end showcase of Python OOP concepts and system capabilities."""
    today = date.today()
    print("=" * 80)
    print("PYTHON OOP ARCHITECTURE SHOWCASE (docs.python.org/3/tutorial/classes.html)")
    print("=" * 80)

    # 1. Abstraction check (ABC cannot be instantiated)
    try:
        LibraryItem("ERR-1", "Should Fail", 10.0)  # type: ignore[abstract]
    except TypeError as exc:
        print(f"[1. Abstraction] Instantiating LibraryItem/Item blocked cleanly:\n    {exc}")

    # 2. Polymorphic instances + cooperative MRO
    book = Book("BK-901", "Design Patterns", 54.95, "Gamma et al.", 395, "978-0-201-63361-0", "CS")
    magazine = Magazine("MG-902", "Python Monthly", 12.50, 108, "PSF Media", 64, "Dec 2026")
    media = DigitalMedia("DM-903", "Asyncio Deep Dive", 89.00, "mp4", 940.0, 185, "ENT-ASYNC-01")
    print(f"[2. MRO & Inheritance] Book MRO -> {[cls.__name__ for cls in Book.__mro__]}")

    # 3. Encapsulation & Property Validation
    try:
        book.price = -25.0
    except ValidationError as exc:
        print(f"[3. Encapsulation] ValidationError caught on negative price:\n    {exc}")

    # 4. Dunder methods (__str__, __repr__, __len__, __eq__)
    duplicate_book = Book("BK-901", "Design Patterns Duplicate", 54.95, "Gamma et al.", 395)
    print(f"[4. Dunder Methods] str(book)  -> {book}")
    print(f"                    repr(mag)  -> {magazine!r}")
    print(f"                    len(book)={len(book)} | len(mag)={len(magazine)} | len(media)={len(media)}")
    print(f"                    book == duplicate_book -> {book == duplicate_book}")
    print(f"                    isinstance(book, Item) -> {isinstance(book, Item)}")

    # 5. Inventory Manager, Checkout/Return, Iterators/Generators, Audit Report
    manager = Manager("Datheon Showcase Inventory")
    for item in (book, magazine, media):
        manager.add_item(item, actor="Demo Seeder")

    manager.checkout_item("BK-901", "Elena Rostova", borrow_date=today - timedelta(days=18))
    manager.checkout_item("MG-902", "Marcus Vance", borrow_date=today - timedelta(days=9))
    manager.checkout_item("DM-903", "Sora Takahashi", borrow_date=today - timedelta(days=2))

    # Return Magazine (9 days borrowed, 7-day limit -> 2 days overdue * $2.00 = $4.00)
    fee_collected = manager.return_item("MG-902", return_date=today)
    print(f"\n[5. Polymorphic Return] MG-902 returned -> Fee Collected: ${fee_collected:.2f}")

    # Iteration via __iter__ & lazy overdue generator
    overdue_ids = [item.item_id for item in manager.iter_overdue(as_of=today)]
    print(f"[6. Iterators/Generators] Total tracked={len(manager)} | Overdue IDs={overdue_ids}")

    print("\n" + manager.generate_audit_report(as_of=today))
    print("\n" + manager.generate_summary_report(as_of=today))


def _load_initial_manager(data_file: Path, *, fresh: bool) -> Manager:
    if fresh:
        return Manager()
    if data_file.exists():
        return Manager.load_from_json(data_file)
    if DEFAULT_SAMPLE_PATH.exists():
        return Manager.load_from_json(DEFAULT_SAMPLE_PATH)
    return Manager()


def main(argv: list[str] | None = None) -> int:
    """Parse CLI arguments and run either demo mode or interactive mode."""
    parser = argparse.ArgumentParser(
        description="Enterprise Smart Inventory & Asset System"
    )
    parser.add_argument(
        "--file",
        type=Path,
        default=DEFAULT_RUNTIME_PATH,
        help="Path to JSON inventory file for loading and saving.",
    )
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="Start with an empty inventory catalog instead of loading saved/sample data.",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run a non-interactive end-to-end OOP and audit demonstration.",
    )
    args = parser.parse_args(argv)

    if args.demo:
        run_oop_demo()
        return 0

    try:
        manager = _load_initial_manager(args.file, fresh=args.fresh)
    except (InventoryError, OSError) as exc:
        print(f"[ERROR] Could not initialize inventory: {exc}", file=sys.stderr)
        return 1

    cli = InventoryCLI(manager=manager, save_path=args.file)
    try:
        cli.run()
    except (KeyboardInterrupt, EOFError):
        print("\nSession terminated by user.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
