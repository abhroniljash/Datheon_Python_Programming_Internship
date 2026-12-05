"""Inventory tracking, checkout workflows, persistence, and tabular audit reporting.

Implements the ``Manager`` class (aliased as ``InventoryManager``) following the
guidance of Python's official Classes tutorial
(https://docs.python.org/3/tutorial/classes.html):

- **Class vs. Instance Variables (9.3.5):** Mutable collections (``_items``,
  ``_audit_logs``) are initialized inside ``__init__`` per instance so separate
  ``Manager`` instances never share state unintentionally.
- **Data vs. Method Naming Discipline (9.4):** Manager actions use verbs
  (``add_item``, ``checkout_item``, ``return_item``, ``generate_audit_report``),
  while properties and backing data use nouns (``organization_name``,
  ``audit_logs``, ``total_asset_value``).
- **Iterators, Generators, and Generator Expressions (9.8, 9.9, 9.10):**
  ``Manager`` supports ``for item in manager:`` iteration via ``__iter__``,
  exposes lazy filtering generators (``iter_available``, ``iter_borrowed``,
  ``iter_overdue``, ``iter_by_type``), and computes aggregate valuations and
  fees using generator expressions.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from datetime import date, datetime
import json
from pathlib import Path
from typing import Any, ClassVar, TypeVar

from models import (
    AuditRecord,
    Book,
    CheckoutError,
    DigitalMedia,
    DuplicateItemError,
    Item,
    ItemNotFoundError,
    LibraryItem,
    Magazine,
    ValidationError,
    item_from_dict,
)

__all__ = [
    "Manager",
    "InventoryManager",
]

T = TypeVar("T", bound=LibraryItem)


class Manager:
    """Central asset inventory manager handling circulation, fees, and audits."""

    DEFAULT_REPORT_TITLE: ClassVar[str] = "ENTERPRISE SMART INVENTORY & ASSET AUDIT REPORT"
    DEFAULT_ORG_NAME: ClassVar[str] = "Datheon Enterprise Knowledge Hub"

    def __init__(self, organization_name: str = DEFAULT_ORG_NAME) -> None:
        self.__organization_name: str = ""
        self.organization_name = organization_name
        # Per-instance mutable structures (Tutorial Section 9.3.5)
        self._items: dict[str, LibraryItem] = {}
        self._audit_logs: list[AuditRecord] = []

    # --- Encapsulated Properties ---

    @property
    def organization_name(self) -> str:
        """Display name of the organization owning this inventory."""
        return self.__organization_name

    @organization_name.setter
    def organization_name(self, value: str) -> None:
        if not isinstance(value, str) or not value.strip():
            raise ValidationError("'organization_name' must be a non-empty string.")
        self.__organization_name = value.strip()

    @property
    def audit_logs(self) -> tuple[AuditRecord, ...]:
        """Immutable snapshot of chronological inventory audit records."""
        return tuple(self._audit_logs)

    @property
    def total_asset_value(self) -> float:
        """Combined valuation of all tracked assets (Section 9.10 generator expr)."""
        return round(sum(item.price for item in self._items.values()), 2)

    # --- Internal Helpers ---

    @staticmethod
    def _normalize_item_id(item_id: str) -> str:
        if not isinstance(item_id, str) or not item_id.strip():
            raise ValidationError("'item_id' must be a non-empty string.")
        return item_id.strip()

    def _record_audit(
        self,
        action: str,
        item: LibraryItem,
        actor: str,
        details: str,
        fee_charged: float = 0.0,
    ) -> None:
        self._audit_logs.append(
            AuditRecord(
                timestamp=datetime.now(),
                action=action,
                item_id=item.item_id,
                item_title=item.title,
                actor=actor,
                details=details,
                fee_charged=round(fee_charged, 2),
            )
        )

    @staticmethod
    def _truncate(text: str, max_width: int) -> str:
        if len(text) <= max_width:
            return text
        if max_width <= 3:
            return text[:max_width]
        return f"{text[: max_width - 3]}..."

    @staticmethod
    def _format_table(
        headers: Sequence[str],
        rows: Sequence[Sequence[str]],
        alignments: Sequence[str] | None = None,
    ) -> str:
        """Render an ASCII box table with consistent dynamic column widths."""
        col_count = len(headers)
        resolved_align = list(alignments) if alignments else ["<"] * col_count
        if len(resolved_align) != col_count:
            raise ValueError("Alignment specification length must match header count.")

        widths = [len(h) for h in headers]
        for row in rows:
            for idx, cell in enumerate(row):
                widths[idx] = max(widths[idx], len(str(cell)))

        border = "+" + "+".join("-" * (w + 2) for w in widths) + "+"

        def format_row(values: Sequence[str]) -> str:
            cells = [
                f" {str(val):{resolved_align[idx]}{widths[idx]}} "
                for idx, val in enumerate(values)
            ]
            return "|" + "|".join(cells) + "|"

        lines = [border, format_row(headers), border]
        if rows:
            lines.extend(format_row(row) for row in rows)
        else:
            empty_msg = "No records found."
            total_inner = sum(widths) + (3 * (col_count - 1))
            lines.append(f"| {empty_msg:<{max(total_inner, len(empty_msg))}} |")
        lines.append(border)
        return "\n".join(lines)

    # --- Catalog & Circulation Operations ---

    def add_item(self, item: LibraryItem, *, actor: str = "System") -> None:
        """Register a new ``LibraryItem`` in the inventory."""
        if not isinstance(item, LibraryItem):
            raise ValidationError(
                f"Expected a LibraryItem instance, got {type(item).__name__}."
            )
        if item.item_id in self._items:
            raise DuplicateItemError(
                f"An item with ID '{item.item_id}' is already registered in inventory."
            )
        self._items[item.item_id] = item
        self._record_audit(
            action="ADDED",
            item=item,
            actor=actor,
            details=f"Registered {item.ITEM_CATEGORY} valued at {item.CURRENCY_SYMBOL}{item.price:.2f}",
        )

    def remove_item(self, item_id: str, *, actor: str = "System") -> LibraryItem:
        """Remove an available asset from inventory and return it."""
        item = self.get_item(item_id)
        if item.is_borrowed:
            raise CheckoutError(
                f"Cannot remove '{item.item_id}' ({item.title}) while checked out to "
                f"{item.borrower or 'a borrower'}."
            )
        removed = self._items.pop(item.item_id)
        self._record_audit(
            action="REMOVED",
            item=removed,
            actor=actor,
            details=f"Retired {removed.ITEM_CATEGORY} from active inventory",
        )
        return removed

    def get_item(self, item_id: str) -> LibraryItem:
        """Look up an item by ID or raise ``ItemNotFoundError``."""
        normalized = self._normalize_item_id(item_id)
        if normalized not in self._items:
            raise ItemNotFoundError(f"Item '{normalized}' was not found in inventory.")
        return self._items[normalized]

    def update_item_price(
        self,
        item_id: str,
        new_price: float,
        *,
        actor: str = "System Admin",
    ) -> float:
        """Update an asset's valuation through its validated setter and log the change."""
        item = self.get_item(item_id)
        old_price = item.price
        item.price = new_price
        self._record_audit(
            action="PRICE_UPDATED",
            item=item,
            actor=actor,
            details=(
                f"Valuation changed from {item.CURRENCY_SYMBOL}{old_price:.2f} "
                f"to {item.CURRENCY_SYMBOL}{item.price:.2f}"
            ),
        )
        return item.price

    def checkout_item(
        self,
        item_id: str,
        borrower: str,
        borrow_date: date | str | None = None,
    ) -> date:
        """Check out an available item to ``borrower`` and return the due date."""
        item = self.get_item(item_id)
        due = item.checkout(borrower=borrower, borrow_date=borrow_date)
        self._record_audit(
            action="CHECKED_OUT",
            item=item,
            actor=item.borrower or borrower,
            details=f"Borrowed on {item.borrow_date}; due {due}",
        )
        return due

    def return_item(
        self,
        item_id: str,
        return_date: date | str | None = None,
    ) -> float:
        """Process return of a borrowed item and record any polymorphic fee."""
        item = self.get_item(item_id)
        borrower_name = item.borrower or "Unknown"
        borrow_start = item.borrow_date
        fee = item.mark_returned(return_date=return_date)
        resolved_return = LibraryItem.resolve_date(return_date)
        self._record_audit(
            action="RETURNED",
            item=item,
            actor=borrower_name,
            details=(
                f"Checked in on {resolved_return.isoformat()} "
                f"(borrowed {borrow_start.isoformat() if borrow_start else 'N/A'})"
            ),
            fee_charged=fee,
        )
        return fee

    # --- Iterators, Generators & Queries (Tutorial Sections 9.8, 9.9, 9.10) ---

    def iter_available(self) -> Iterator[LibraryItem]:
        """Yield all items currently available for checkout."""
        for item in self._items.values():
            if not item.is_borrowed:
                yield item

    def iter_borrowed(self) -> Iterator[LibraryItem]:
        """Yield all items currently checked out."""
        for item in self._items.values():
            if item.is_borrowed:
                yield item

    def iter_overdue(self, as_of: date | str | None = None) -> Iterator[LibraryItem]:
        """Yield all checked-out items that are overdue as of ``as_of``."""
        for item in self.iter_borrowed():
            if item.is_overdue(as_of=as_of):
                yield item

    def iter_by_type(self, item_type: type[T]) -> Iterator[T]:
        """Yield all items matching the given ``LibraryItem`` subclass."""
        if not isinstance(item_type, type) or not issubclass(item_type, LibraryItem):
            raise ValidationError(
                "'item_type' must be LibraryItem or a subclass of LibraryItem."
            )
        for item in self._items.values():
            if isinstance(item, item_type):
                yield item

    def search_items(self, query: str) -> list[LibraryItem]:
        """Search items case-insensitively across ID, title, category, borrower, and metadata."""
        cleaned = self._normalize_item_id(query).lower()
        return [
            item
            for item in self._items.values()
            if cleaned in item.item_id.lower()
            or cleaned in item.title.lower()
            or cleaned in item.ITEM_CATEGORY.lower()
            or (item.borrower is not None and cleaned in item.borrower.lower())
            or cleaned in item.display_metadata().lower()
        ]

    # --- Analytics & Reporting ---

    def calculate_total_accrued_fees(self, as_of: date | str | None = None) -> float:
        """Sum currently accruing fees across all borrowed items (generator expr)."""
        return round(sum(item.calculate_fee(as_of=as_of) for item in self.iter_borrowed()), 2)

    def calculate_collected_fees(self) -> float:
        """Sum all fees collected from completed returns in the audit log."""
        return round(sum(record.fee_charged for record in self._audit_logs), 2)

    def get_category_breakdown(self) -> dict[str, dict[str, int | float]]:
        """Aggregate item counts, checkout state, and valuation per category."""
        breakdown: dict[str, dict[str, int | float]] = {}
        for item in self._items.values():
            bucket = breakdown.setdefault(
                item.ITEM_CATEGORY,
                {"total": 0, "available": 0, "borrowed": 0, "value": 0.0},
            )
            bucket["total"] = int(bucket["total"]) + 1
            if item.is_borrowed:
                bucket["borrowed"] = int(bucket["borrowed"]) + 1
            else:
                bucket["available"] = int(bucket["available"]) + 1
            bucket["value"] = round(float(bucket["value"]) + item.price, 2)
        return breakdown

    def generate_summary_report(self, as_of: date | str | None = None) -> str:
        """Generate a tabular category summary report."""
        resolved_date = LibraryItem.resolve_date(as_of)
        breakdown = self.get_category_breakdown()
        headers = ["Category", "Total", "Available", "Borrowed", "Total Value"]
        rows: list[list[str]] = []
        for category, stats in sorted(breakdown.items()):
            rows.append(
                [
                    category,
                    str(stats["total"]),
                    str(stats["available"]),
                    str(stats["borrowed"]),
                    f"${float(stats['value']):,.2f}",
                ]
            )

        table = self._format_table(headers, rows, alignments=["<", ">", ">", ">", ">"])
        overdue_count = sum(1 for _ in self.iter_overdue(as_of=resolved_date))
        accrued = self.calculate_total_accrued_fees(as_of=resolved_date)
        collected = self.calculate_collected_fees()
        return (
            f"=== CATEGORY SUMMARY ({self.organization_name} | As of {resolved_date.isoformat()}) ===\n"
            f"{table}\n"
            f"Overdue Items: {overdue_count} | "
            f"Accrued Open Fees: ${accrued:,.2f} | "
            f"Collected Fees: ${collected:,.2f}"
        )

    def generate_audit_report(
        self,
        as_of: date | str | None = None,
        *,
        include_history: bool = True,
        history_limit: int = 10,
    ) -> str:
        """Generate a comprehensive tabular inventory and transaction audit report."""
        resolved_date = LibraryItem.resolve_date(as_of)
        headers = [
            "ID",
            "Category",
            "Title",
            "Size/Len",
            "Price",
            "Status",
            "Borrower",
            "Borrow Date",
            "Due Date",
            "Accrued Fee",
        ]
        rows: list[list[str]] = []
        for item in sorted(self._items.values(), key=lambda entry: entry.item_id):
            if not item.is_borrowed:
                status = "Available"
            elif item.is_overdue(as_of=resolved_date):
                status = f"OVERDUE ({item.overdue_days(as_of=resolved_date)}d)"
            else:
                status = "Checked Out"

            rows.append(
                [
                    item.item_id,
                    item.ITEM_CATEGORY,
                    self._truncate(item.title, 28),
                    item.length_label,
                    f"{item.CURRENCY_SYMBOL}{item.price:,.2f}",
                    status,
                    self._truncate(item.borrower or "-", 16),
                    item.borrow_date.isoformat() if item.borrow_date else "-",
                    item.due_date.isoformat() if item.due_date else "-",
                    f"{item.CURRENCY_SYMBOL}{item.calculate_fee(as_of=resolved_date):,.2f}",
                ]
            )

        inventory_table = self._format_table(
            headers,
            rows,
            alignments=["<", "<", "<", ">", ">", "<", "<", "<", "<", ">"],
        )

        total_count = len(self)
        borrowed_count = sum(1 for _ in self.iter_borrowed())
        available_count = total_count - borrowed_count
        overdue_count = sum(1 for _ in self.iter_overdue(as_of=resolved_date))
        accrued_fees = self.calculate_total_accrued_fees(as_of=resolved_date)
        collected_fees = self.calculate_collected_fees()

        sections = [
            "=" * 96,
            f"{self.DEFAULT_REPORT_TITLE}",
            f"Organization : {self.organization_name}",
            f"Audit Date   : {resolved_date.isoformat()}",
            "=" * 96,
            inventory_table,
            (
                f"Totals -> Assets: {total_count} | Available: {available_count} | "
                f"Borrowed: {borrowed_count} | Overdue: {overdue_count} | "
                f"Catalog Value: ${self.total_asset_value:,.2f} | "
                f"Accrued Fees: ${accrued_fees:,.2f} | Collected Fees: ${collected_fees:,.2f}"
            ),
        ]

        if include_history:
            recent_logs = self._audit_logs[-history_limit:] if history_limit > 0 else []
            log_headers = ["Timestamp", "Action", "Item ID", "Title", "Actor", "Fee", "Details"]
            log_rows = [
                [
                    rec.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                    rec.action,
                    rec.item_id,
                    self._truncate(rec.item_title, 22),
                    self._truncate(rec.actor, 14),
                    f"${rec.fee_charged:,.2f}",
                    self._truncate(rec.details, 38),
                ]
                for rec in recent_logs
            ]
            sections.extend(
                [
                    "",
                    f"Recent Audit Trail (showing last {len(log_rows)} of {len(self._audit_logs)} events):",
                    self._format_table(
                        log_headers,
                        log_rows,
                        alignments=["<", "<", "<", "<", "<", ">", "<"],
                    ),
                ]
            )

        return "\n".join(sections)

    # --- JSON Persistence ---

    def save_to_json(self, filepath: str | Path) -> Path:
        """Persist the full catalog and audit trail to a UTF-8 JSON file."""
        target = Path(filepath)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "organization_name": self.organization_name,
            "items": [item.to_dict() for item in self._items.values()],
            "audit_logs": [record.to_dict() for record in self._audit_logs],
        }
        target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return target

    @classmethod
    def load_from_json(cls, filepath: str | Path) -> Manager:
        """Load an inventory ``Manager`` and its polymorphic items from JSON."""
        source = Path(filepath)
        if not source.exists():
            raise FileNotFoundError(f"Inventory data file not found: {source}")
        raw_text = source.read_text(encoding="utf-8")
        try:
            payload = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise ValidationError(f"Invalid JSON in '{source}': {exc}") from exc

        if not isinstance(payload, dict):
            raise ValidationError("Inventory JSON root must be an object.")

        manager = cls(
            organization_name=payload.get("organization_name", cls.DEFAULT_ORG_NAME)
        )
        for entry in payload.get("items", []):
            item = item_from_dict(entry)
            if item.item_id in manager._items:
                raise DuplicateItemError(
                    f"Duplicate item_id '{item.item_id}' in persisted JSON file."
                )
            manager._items[item.item_id] = item

        manager._audit_logs = [
            AuditRecord.from_dict(record_data)
            for record_data in payload.get("audit_logs", [])
        ]
        return manager

    # --- Dunder / Container Protocol Methods ---

    def __iter__(self) -> Iterator[LibraryItem]:
        yield from self._items.values()

    def __len__(self) -> int:
        return len(self._items)

    def __contains__(self, item_or_id: object) -> bool:
        if isinstance(item_or_id, LibraryItem):
            existing = self._items.get(item_or_id.item_id)
            return existing == item_or_id
        if isinstance(item_or_id, str):
            return item_or_id.strip() in self._items
        return False

    def __getitem__(self, item_id: str) -> LibraryItem:
        return self.get_item(item_id)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Manager):
            return NotImplemented
        return (
            self.organization_name == other.organization_name
            and self._items == other._items
        )

    def __str__(self) -> str:
        borrowed = sum(1 for _ in self.iter_borrowed())
        return (
            f"Manager('{self.organization_name}': {len(self)} items, "
            f"{borrowed} borrowed, total value ${self.total_asset_value:,.2f})"
        )

    def __repr__(self) -> str:
        return (
            f"Manager(organization_name={self.organization_name!r}, "
            f"item_count={len(self)})"
        )


# Convenient descriptive alias alongside primary 'Manager' name
InventoryManager = Manager


def _run_module_demo() -> None:
    """Self-contained demonstration when executing ``python inventory.py`` directly."""
    from datetime import timedelta

    manager = Manager("Datheon Engineering Asset Library")
    today = date.today()

    assets: list[Item] = [
        Book(
            item_id="BK-101",
            title="Fluent Python",
            price=64.99,
            author="Luciano Ramalho",
            page_count=1012,
            isbn="978-1-492-05635-5",
            genre="Software Engineering",
        ),
        Magazine(
            item_id="MG-204",
            title="IEEE Software Quarterly",
            price=18.50,
            issue_number=42,
            publisher="IEEE Computer Society",
            page_count=96,
            publication_period="Q4 2026",
        ),
        DigitalMedia(
            item_id="DM-309",
            title="Distributed Systems Architecture Video Series",
            price=129.00,
            media_format="mp4",
            file_size_mb=2450.0,
            duration_minutes=420,
            license_key="ENT-DSA-9921",
        ),
    ]

    for asset in assets:
        manager.add_item(asset, actor="Catalog Loader")

    # Simulate an active loan and an overdue loan
    manager.checkout_item("BK-101", borrower="A. Sharma", borrow_date=today - timedelta(days=5))
    manager.checkout_item("DM-309", borrower="M. Chen", borrow_date=today - timedelta(days=14))

    # Return Magazine after borrowing 10 days ago (7-day window -> 3 days overdue @ $2/day)
    manager.checkout_item("MG-204", borrower="R. Patel", borrow_date=today - timedelta(days=10))
    collected = manager.return_item("MG-204", return_date=today)

    print(f"Processed return for MG-204 -> Fee Collected: ${collected:.2f}\n")
    print(manager.generate_audit_report(as_of=today))


if __name__ == "__main__":
    _run_module_demo()
