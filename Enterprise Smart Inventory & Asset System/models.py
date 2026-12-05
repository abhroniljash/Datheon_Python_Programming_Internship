"""Domain models and abstractions for the Enterprise Smart Inventory & Asset System.

This module implements the core object-oriented hierarchy following the
conventions and architectural guidance from Python's official Classes tutorial
(https://docs.python.org/3/tutorial/classes.html):

- **Scopes & Namespaces (9.2):** Explicit ``__all__`` exports and clean
  separation of module constants, class configuration, and instance state.
- **Class vs. Instance Variables (9.3.5):** Class variables hold immutable
  configuration constants (``DEFAULT_LOAN_DAYS``, ``DAILY_LATE_FEE``), whereas
  all mutable per-object state is created inside ``__init__``.
- **Method vs. Data Naming Discipline (9.4):** Data attributes and properties
  use nouns (``price``, ``borrow_date``, ``title``) while methods use verbs
  (``calculate_fee``, ``display_metadata``, ``checkout``, ``mark_returned``) so
  data attributes never shadow method attributes.
- **Inheritance & Cooperative Multiple Inheritance (9.5 / 9.5.1):**
  ``LibraryItem`` (aliased as ``Item``) combines ``AuditableMixin`` and
  ``abc.ABC`` using cooperative ``super().__init__()`` calls, and concrete
  subclasses (``Book``, ``Magazine``, ``DigitalMedia``) specialize behavior via
  method overriding and ``super()``.
- **Private Variables & Encapsulation (9.6):** Sensitive state uses name
  mangling (``__price``, ``__borrow_date``, ``__borrower``, etc.) to avoid
  subclass attribute clashes while exposing validated ``@property`` accessors.
- **Structured Record Types (9.7):** Frozen ``@dataclass`` value objects
  represent immutable audit records.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import math
from typing import Any, ClassVar

__all__ = [
    "InventoryError",
    "ValidationError",
    "DuplicateItemError",
    "ItemNotFoundError",
    "CheckoutError",
    "ReturnError",
    "AuditRecord",
    "AuditableMixin",
    "LibraryItem",
    "Item",
    "Book",
    "Magazine",
    "DigitalMedia",
    "item_from_dict",
]


# ---------------------------------------------------------------------------
# Domain Exceptions
# ---------------------------------------------------------------------------


class InventoryError(Exception):
    """Base exception for all inventory and asset system errors."""


class ValidationError(InventoryError, ValueError):
    """Raised when an attribute or input fails domain validation."""


class DuplicateItemError(InventoryError):
    """Raised when attempting to register an item with an existing ID."""


class ItemNotFoundError(InventoryError, KeyError):
    """Raised when a requested item ID does not exist in inventory."""


class CheckoutError(InventoryError):
    """Raised when an invalid checkout or removal operation is attempted."""


class ReturnError(InventoryError):
    """Raised when an invalid return operation is attempted."""


# ---------------------------------------------------------------------------
# Structured Record Type (Tutorial Section 9.7)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class AuditRecord:
    """Immutable record representing an inventory lifecycle event."""

    timestamp: datetime
    action: str
    item_id: str
    item_title: str
    actor: str
    details: str
    fee_charged: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        """Serialize the audit record to a JSON-compatible dictionary."""
        return {
            "timestamp": self.timestamp.isoformat(timespec="seconds"),
            "action": self.action,
            "item_id": self.item_id,
            "item_title": self.item_title,
            "actor": self.actor,
            "details": self.details,
            "fee_charged": round(self.fee_charged, 2),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> AuditRecord:
        """Reconstruct an ``AuditRecord`` from serialized dictionary data."""
        return cls(
            timestamp=datetime.fromisoformat(str(payload["timestamp"])),
            action=str(payload["action"]),
            item_id=str(payload["item_id"]),
            item_title=str(payload["item_title"]),
            actor=str(payload["actor"]),
            details=str(payload["details"]),
            fee_charged=float(payload.get("fee_charged", 0.0)),
        )


# ---------------------------------------------------------------------------
# Cooperative Mixin (Tutorial Section 9.5.1 - Multiple Inheritance)
# ---------------------------------------------------------------------------


class AuditableMixin:
    """Mixin providing per-instance lifecycle event tracking.

    Note on Section 9.3.5: The internal list ``_lifecycle_events`` is created
    inside ``__init__`` per instance rather than as a mutable class attribute.
    """

    def __init__(self) -> None:
        self._lifecycle_events: list[str] = []
        super().__init__()

    def record_lifecycle_event(self, description: str) -> None:
        """Append a clean description to this instance's lifecycle log."""
        cleaned = str(description).strip()
        if not cleaned:
            raise ValidationError("Lifecycle event description cannot be empty.")
        stamp = datetime.now().isoformat(timespec="seconds")
        self._lifecycle_events.append(f"[{stamp}] {cleaned}")

    @property
    def lifecycle_events(self) -> tuple[str, ...]:
        """Return an immutable snapshot of this instance's lifecycle events."""
        return tuple(self._lifecycle_events)


# ---------------------------------------------------------------------------
# Abstract Base Class (LibraryItem / Item)
# ---------------------------------------------------------------------------


class LibraryItem(AuditableMixin, ABC):
    """Abstract base class representing a trackable enterprise asset or library item.

    Encapsulates core asset attributes using name-mangled private storage
    (``__item_id``, ``__title``, ``__price``, ``__borrow_date``, ``__borrower``)
    paired with validated ``@property`` descriptors.
    """

    # Immutable class-level configuration (Tutorial Section 9.3.5)
    ITEM_CATEGORY: ClassVar[str] = "LibraryItem"
    DEFAULT_LOAN_DAYS: ClassVar[int] = 14
    DAILY_LATE_FEE: ClassVar[float] = 1.00
    CURRENCY_SYMBOL: ClassVar[str] = "$"
    LENGTH_UNIT: ClassVar[str] = "pp"

    def __init__(
        self,
        item_id: str,
        title: str,
        price: float,
        *,
        borrow_date: date | str | None = None,
        borrower: str | None = None,
    ) -> None:
        super().__init__()
        self.__item_id: str = self._validate_non_empty_text(item_id, "item_id")
        self.__title: str = ""
        self.__price: float = 0.0
        self.__borrow_date: date | None = None
        self.__borrower: str | None = None

        self.title = title
        self.price = price
        self.borrow_date = borrow_date
        if borrower is not None:
            self.borrower = borrower
            if self.borrow_date is None:
                self.borrow_date = date.today()

        self.record_lifecycle_event(f"Initialized {self.ITEM_CATEGORY} '{self.title}' ({self.item_id})")

    # --- Internal validation helpers (non-public API by '_' convention) ---

    @staticmethod
    def _validate_non_empty_text(value: object, field_name: str) -> str:
        if not isinstance(value, str):
            raise ValidationError(f"'{field_name}' must be a string, got {type(value).__name__}.")
        cleaned = value.strip()
        if not cleaned:
            raise ValidationError(f"'{field_name}' cannot be empty or whitespace.")
        return cleaned

    @staticmethod
    def _validate_positive_int(value: object, field_name: str, *, minimum: int = 1) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValidationError(f"'{field_name}' must be an integer, got {type(value).__name__}.")
        if value < minimum:
            raise ValidationError(f"'{field_name}' must be at least {minimum}, got {value}.")
        return value

    @staticmethod
    def _validate_numeric(value: object, field_name: str, *, minimum: float = 0.0) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValidationError(f"'{field_name}' must be a number, got {type(value).__name__}.")
        numeric = float(value)
        if not math.isfinite(numeric):
            raise ValidationError(f"'{field_name}' must be a finite number.")
        if numeric < minimum:
            raise ValidationError(f"'{field_name}' cannot be less than {minimum}, got {value}.")
        return round(numeric, 2)

    @staticmethod
    def normalize_date(value: object, field_name: str = "date") -> date | None:
        """Parse ``None``, ``date``, ``datetime``, or ISO ``YYYY-MM-DD`` string."""
        if value is None:
            return None
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                return None
            try:
                return date.fromisoformat(cleaned)
            except ValueError as exc:
                raise ValidationError(
                    f"'{field_name}' must be a valid ISO date (YYYY-MM-DD), got {value!r}."
                ) from exc
        raise ValidationError(
            f"'{field_name}' must be a date, ISO date string, or None, got {type(value).__name__}."
        )

    @classmethod
    def resolve_date(cls, as_of: date | str | None = None) -> date:
        """Resolve an optional date reference, defaulting to ``date.today()``."""
        parsed = cls.normalize_date(as_of, "as_of")
        return parsed if parsed is not None else date.today()

    # --- Encapsulated Properties (Tutorial Section 9.6) ---

    @property
    def item_id(self) -> str:
        """Unique immutable asset identifier."""
        return self.__item_id

    @property
    def title(self) -> str:
        """Human-readable title of the asset."""
        return self.__title

    @title.setter
    def title(self, value: str) -> None:
        self.__title = self._validate_non_empty_text(value, "title")

    @property
    def price(self) -> float:
        """Replacement or acquisition valuation of the asset."""
        return self.__price

    @price.setter
    def price(self, value: float) -> None:
        self.__price = self._validate_numeric(value, "price", minimum=0.0)

    @property
    def borrow_date(self) -> date | None:
        """Date the asset was checked out, or ``None`` if currently available."""
        return self.__borrow_date

    @borrow_date.setter
    def borrow_date(self, value: date | str | None) -> None:
        parsed = self.normalize_date(value, "borrow_date")
        self.__borrow_date = parsed
        if parsed is None:
            self.__borrower = None

    @property
    def borrower(self) -> str | None:
        """Current borrower identifier, or ``None`` when available."""
        return self.__borrower

    @borrower.setter
    def borrower(self, value: str | None) -> None:
        if value is None:
            self.__borrower = None
            return
        self.__borrower = self._validate_non_empty_text(value, "borrower")

    @property
    def is_borrowed(self) -> bool:
        """Whether the item is currently checked out."""
        return self.__borrow_date is not None

    @property
    def loan_period_days(self) -> int:
        """Allowed loan window in days for this asset class."""
        return type(self).DEFAULT_LOAN_DAYS

    @property
    def due_date(self) -> date | None:
        """Expected return date if borrowed, otherwise ``None``."""
        if self.__borrow_date is None:
            return None
        return self.__borrow_date + timedelta(days=self.loan_period_days)

    @property
    def length_label(self) -> str:
        """Polymorphic display string combining ``len(self)`` with its domain unit."""
        return f"{len(self)} {type(self).LENGTH_UNIT}"

    # --- Concrete Lifecycle Methods (Verb names per Section 9.4) ---

    def checkout(self, borrower: str, borrow_date: date | str | None = None) -> date:
        """Mark the asset as checked out to ``borrower`` and return its due date."""
        if self.is_borrowed:
            holder = self.borrower or "another user"
            raise CheckoutError(
                f"Item '{self.item_id}' ({self.title}) is already checked out to {holder} "
                f"since {self.borrow_date}."
            )
        clean_borrower = self._validate_non_empty_text(borrower, "borrower")
        resolved_date = self.resolve_date(borrow_date)
        self.borrow_date = resolved_date
        self.borrower = clean_borrower
        self.record_lifecycle_event(f"Checked out to '{clean_borrower}' on {resolved_date.isoformat()}")
        assert self.due_date is not None
        return self.due_date

    def mark_returned(self, return_date: date | str | None = None) -> float:
        """Mark the asset as returned and return any accrued fee."""
        if not self.is_borrowed or self.borrow_date is None:
            raise ReturnError(f"Item '{self.item_id}' ({self.title}) is not currently checked out.")
        resolved_return = self.resolve_date(return_date)
        if resolved_return < self.borrow_date:
            raise ReturnError(
                f"Return date ({resolved_return.isoformat()}) cannot precede "
                f"borrow date ({self.borrow_date.isoformat()})."
            )
        fee = self.calculate_fee(as_of=resolved_return)
        previous_borrower = self.borrower or "Unknown"
        self.borrow_date = None
        self.borrower = None
        self.record_lifecycle_event(
            f"Returned by '{previous_borrower}' on {resolved_return.isoformat()} "
            f"(fee: {self.CURRENCY_SYMBOL}{fee:.2f})"
        )
        return fee

    def days_borrowed(self, as_of: date | str | None = None) -> int:
        """Return total elapsed days since checkout, or 0 if available."""
        if not self.is_borrowed or self.borrow_date is None:
            return 0
        resolved_date = self.resolve_date(as_of)
        if resolved_date < self.borrow_date:
            raise ValidationError(
                f"Reference date ({resolved_date.isoformat()}) cannot precede "
                f"borrow date ({self.borrow_date.isoformat()})."
            )
        return (resolved_date - self.borrow_date).days

    def overdue_days(self, as_of: date | str | None = None) -> int:
        """Return number of days past the allowed loan window."""
        elapsed = self.days_borrowed(as_of=as_of)
        return max(0, elapsed - self.loan_period_days)

    def is_overdue(self, as_of: date | str | None = None) -> bool:
        """Return ``True`` if the item is checked out past its due date."""
        return self.overdue_days(as_of=as_of) > 0

    def to_dict(self) -> dict[str, Any]:
        """Serialize common item fields; subclasses extend via ``super().to_dict()``."""
        return {
            "type": self.ITEM_CATEGORY,
            "item_id": self.item_id,
            "title": self.title,
            "price": self.price,
            "borrow_date": self.borrow_date.isoformat() if self.borrow_date else None,
            "borrower": self.borrower,
        }

    def _format_status_line(self) -> str:
        """Return a consistent status description shared across subclass metadata cards."""
        if not self.is_borrowed:
            return "Available"
        return (
            f"Checked Out to {self.borrower or 'Unspecified'} "
            f"(Borrowed: {self.borrow_date}, Due: {self.due_date})"
        )

    @staticmethod
    def _extract_base_kwargs(payload: dict[str, Any]) -> dict[str, Any]:
        """Extract base constructor keyword arguments from a serialized dictionary."""
        return {
            "item_id": payload["item_id"],
            "title": payload["title"],
            "price": payload["price"],
            "borrow_date": payload.get("borrow_date"),
            "borrower": payload.get("borrower"),
        }

    @classmethod
    @abstractmethod
    def from_dict(cls, payload: dict[str, Any]) -> LibraryItem:
        """Reconstruct an instance of this item class from a serialized dictionary."""

    # --- Abstract Contract ---

    @abstractmethod
    def calculate_fee(self, as_of: date | str | None = None) -> float:
        """Calculate accrued borrowing or overdue fees for this asset."""

    @abstractmethod
    def display_metadata(self) -> str:
        """Return a formatted multiline metadata summary for this asset."""

    @abstractmethod
    def __len__(self) -> int:
        """Return the primary integer magnitude of the asset (pages, minutes, etc.)."""

    # --- Dunder / Magic Methods ---

    def __str__(self) -> str:
        status = (
            f"Checked Out ({self.borrower or 'Unspecified'}, due {self.due_date})"
            if self.is_borrowed
            else "Available"
        )
        return (
            f"[{self.ITEM_CATEGORY} | {self.item_id}] \"{self.title}\" "
            f"({self.CURRENCY_SYMBOL}{self.price:.2f}) - {status}"
        )

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(item_id={self.item_id!r}, title={self.title!r}, "
            f"price={self.price!r}, borrow_date={self.borrow_date!r}, borrower={self.borrower!r})"
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, LibraryItem):
            return NotImplemented
        return type(self) is type(other) and self.item_id == other.item_id

    def __hash__(self) -> int:
        return hash((type(self), self.item_id))


# Explicit alias supporting both 'LibraryItem' and 'Item' naming from Task 5 specification
Item = LibraryItem


# ---------------------------------------------------------------------------
# Concrete Subclasses (Tutorial Section 9.5 - Inheritance & Polymorphism)
# ---------------------------------------------------------------------------


class Book(LibraryItem):
    """Physical book asset with a 14-day loan window and $1.50/day overdue rate.

    ``len(book)`` returns the total page count.
    """

    ITEM_CATEGORY: ClassVar[str] = "Book"
    DEFAULT_LOAN_DAYS: ClassVar[int] = 14
    DAILY_LATE_FEE: ClassVar[float] = 1.50

    def __init__(
        self,
        item_id: str,
        title: str,
        price: float,
        author: str,
        page_count: int,
        isbn: str = "N/A",
        genre: str = "General",
        *,
        borrow_date: date | str | None = None,
        borrower: str | None = None,
    ) -> None:
        super().__init__(item_id, title, price, borrow_date=borrow_date, borrower=borrower)
        self.__author: str = ""
        self.__page_count: int = 1
        self.__isbn: str = ""
        self.__genre: str = ""

        self.author = author
        self.page_count = page_count
        self.isbn = isbn
        self.genre = genre

    @property
    def author(self) -> str:
        """Primary author of the book."""
        return self.__author

    @author.setter
    def author(self, value: str) -> None:
        self.__author = self._validate_non_empty_text(value, "author")

    @property
    def page_count(self) -> int:
        """Total number of printed pages."""
        return self.__page_count

    @page_count.setter
    def page_count(self, value: int) -> None:
        self.__page_count = self._validate_positive_int(value, "page_count", minimum=1)

    @property
    def isbn(self) -> str:
        """ISBN or catalog reference code."""
        return self.__isbn

    @isbn.setter
    def isbn(self, value: str) -> None:
        self.__isbn = self._validate_non_empty_text(value, "isbn")

    @property
    def genre(self) -> str:
        """Subject genre or classification."""
        return self.__genre

    @genre.setter
    def genre(self, value: str) -> None:
        self.__genre = self._validate_non_empty_text(value, "genre")

    def calculate_fee(self, as_of: date | str | None = None) -> float:
        """Calculate late fee for overdue books ($1.50/day after 14 days)."""
        if not self.is_borrowed:
            return 0.0
        overdue = self.overdue_days(as_of=as_of)
        return round(overdue * self.DAILY_LATE_FEE, 2)

    def display_metadata(self) -> str:
        """Return a formatted metadata card for this book."""
        return (
            f"Category   : {self.ITEM_CATEGORY}\n"
            f"Item ID    : {self.item_id}\n"
            f"Title      : {self.title}\n"
            f"Author     : {self.author}\n"
            f"Genre      : {self.genre}\n"
            f"ISBN       : {self.isbn}\n"
            f"Pages      : {self.page_count}\n"
            f"Price      : {self.CURRENCY_SYMBOL}{self.price:.2f}\n"
            f"Status     : {self._format_status_line()}"
        )

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Book:
        """Reconstruct a ``Book`` from serialized dictionary data."""
        return cls(
            **cls._extract_base_kwargs(payload),
            author=payload["author"],
            page_count=payload["page_count"],
            isbn=payload.get("isbn", "N/A"),
            genre=payload.get("genre", "General"),
        )

    def to_dict(self) -> dict[str, Any]:
        payload = super().to_dict()
        payload.update(
            {
                "author": self.author,
                "page_count": self.page_count,
                "isbn": self.isbn,
                "genre": self.genre,
            }
        )
        return payload

    def __len__(self) -> int:
        return self.page_count

    def __str__(self) -> str:
        base = super().__str__()
        return f"{base} | by {self.author} ({self.page_count} pp.)"

    def __repr__(self) -> str:
        return (
            f"Book(item_id={self.item_id!r}, title={self.title!r}, price={self.price!r}, "
            f"author={self.author!r}, page_count={self.page_count!r}, isbn={self.isbn!r}, "
            f"genre={self.genre!r}, borrow_date={self.borrow_date!r}, borrower={self.borrower!r})"
        )


class Magazine(LibraryItem):
    """Periodical publication with a shorter 7-day loan window and $2.00/day late fee.

    ``len(magazine)`` returns the page count for the issue.
    """

    ITEM_CATEGORY: ClassVar[str] = "Magazine"
    DEFAULT_LOAN_DAYS: ClassVar[int] = 7
    DAILY_LATE_FEE: ClassVar[float] = 2.00

    def __init__(
        self,
        item_id: str,
        title: str,
        price: float,
        issue_number: int,
        publisher: str,
        page_count: int,
        publication_period: str = "Current",
        *,
        borrow_date: date | str | None = None,
        borrower: str | None = None,
    ) -> None:
        super().__init__(item_id, title, price, borrow_date=borrow_date, borrower=borrower)
        self.__issue_number: int = 1
        self.__publisher: str = ""
        self.__page_count: int = 1
        self.__publication_period: str = ""

        self.issue_number = issue_number
        self.publisher = publisher
        self.page_count = page_count
        self.publication_period = publication_period

    @property
    def issue_number(self) -> int:
        """Issue sequence number."""
        return self.__issue_number

    @issue_number.setter
    def issue_number(self, value: int) -> None:
        self.__issue_number = self._validate_positive_int(value, "issue_number", minimum=1)

    @property
    def publisher(self) -> str:
        """Publishing house or organization."""
        return self.__publisher

    @publisher.setter
    def publisher(self, value: str) -> None:
        self.__publisher = self._validate_non_empty_text(value, "publisher")

    @property
    def page_count(self) -> int:
        """Number of pages in this issue."""
        return self.__page_count

    @page_count.setter
    def page_count(self, value: int) -> None:
        self.__page_count = self._validate_positive_int(value, "page_count", minimum=1)

    @property
    def publication_period(self) -> str:
        """Release month, quarter, or volume period."""
        return self.__publication_period

    @publication_period.setter
    def publication_period(self, value: str) -> None:
        self.__publication_period = self._validate_non_empty_text(value, "publication_period")

    def calculate_fee(self, as_of: date | str | None = None) -> float:
        """Calculate late fee for overdue periodicals ($2.00/day after 7 days)."""
        if not self.is_borrowed:
            return 0.0
        overdue = self.overdue_days(as_of=as_of)
        return round(overdue * self.DAILY_LATE_FEE, 2)

    def display_metadata(self) -> str:
        """Return a formatted metadata card for this magazine issue."""
        return (
            f"Category   : {self.ITEM_CATEGORY}\n"
            f"Item ID    : {self.item_id}\n"
            f"Title      : {self.title}\n"
            f"Issue #    : {self.issue_number} ({self.publication_period})\n"
            f"Publisher  : {self.publisher}\n"
            f"Pages      : {self.page_count}\n"
            f"Price      : {self.CURRENCY_SYMBOL}{self.price:.2f}\n"
            f"Status     : {self._format_status_line()}"
        )

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Magazine:
        """Reconstruct a ``Magazine`` from serialized dictionary data."""
        return cls(
            **cls._extract_base_kwargs(payload),
            issue_number=payload["issue_number"],
            publisher=payload["publisher"],
            page_count=payload["page_count"],
            publication_period=payload.get("publication_period", "Current"),
        )

    def to_dict(self) -> dict[str, Any]:
        payload = super().to_dict()
        payload.update(
            {
                "issue_number": self.issue_number,
                "publisher": self.publisher,
                "page_count": self.page_count,
                "publication_period": self.publication_period,
            }
        )
        return payload

    def __len__(self) -> int:
        return self.page_count

    def __str__(self) -> str:
        base = super().__str__()
        return f"{base} | Issue #{self.issue_number} ({self.publisher})"

    def __repr__(self) -> str:
        return (
            f"Magazine(item_id={self.item_id!r}, title={self.title!r}, price={self.price!r}, "
            f"issue_number={self.issue_number!r}, publisher={self.publisher!r}, "
            f"page_count={self.page_count!r}, publication_period={self.publication_period!r}, "
            f"borrow_date={self.borrow_date!r}, borrower={self.borrower!r})"
        )


class DigitalMedia(LibraryItem):
    """Digital asset (eBook, training video, audiobook, or software license).

    Incurs a flat $1.99 digital access/DRM fee whenever borrowed plus $2.50/day
    for overdue returns past the 10-day loan window.

    ``len(digital_media)`` returns ``duration_minutes`` when positive, or the
    rounded ``file_size_mb`` (at least 1) for static digital assets.
    """

    ITEM_CATEGORY: ClassVar[str] = "DigitalMedia"
    DEFAULT_LOAN_DAYS: ClassVar[int] = 10
    DAILY_LATE_FEE: ClassVar[float] = 2.50
    LICENSE_ACCESS_FEE: ClassVar[float] = 1.99

    def __init__(
        self,
        item_id: str,
        title: str,
        price: float,
        media_format: str,
        file_size_mb: float,
        duration_minutes: int = 0,
        license_key: str = "ENTERPRISE-STD",
        *,
        borrow_date: date | str | None = None,
        borrower: str | None = None,
    ) -> None:
        super().__init__(item_id, title, price, borrow_date=borrow_date, borrower=borrower)
        self.__media_format: str = ""
        self.__file_size_mb: float = 0.1
        self.__duration_minutes: int = 0
        self.__license_key: str = ""

        self.media_format = media_format
        self.file_size_mb = file_size_mb
        self.duration_minutes = duration_minutes
        self.license_key = license_key

    @property
    def media_format(self) -> str:
        """Normalized uppercase media format (e.g., PDF, EPUB, MP4, ISO)."""
        return self.__media_format

    @media_format.setter
    def media_format(self, value: str) -> None:
        self.__media_format = self._validate_non_empty_text(value, "media_format").upper()

    @property
    def file_size_mb(self) -> float:
        """Asset footprint in megabytes (must be positive)."""
        return self.__file_size_mb

    @file_size_mb.setter
    def file_size_mb(self, value: float) -> None:
        numeric = self._validate_numeric(value, "file_size_mb", minimum=0.01)
        self.__file_size_mb = numeric

    @property
    def duration_minutes(self) -> int:
        """Media runtime in minutes (0 for non-timed digital files)."""
        return self.__duration_minutes

    @duration_minutes.setter
    def duration_minutes(self, value: int) -> None:
        self.__duration_minutes = self._validate_positive_int(
            value, "duration_minutes", minimum=0
        )

    @property
    def license_key(self) -> str:
        """License seat reference identifier."""
        return self.__license_key

    @license_key.setter
    def license_key(self, value: str) -> None:
        self.__license_key = self._validate_non_empty_text(value, "license_key")

    def calculate_fee(self, as_of: date | str | None = None) -> float:
        """Calculate borrowing fee ($1.99 base DRM fee + $2.50/day overdue)."""
        if not self.is_borrowed:
            return 0.0
        overdue = self.overdue_days(as_of=as_of)
        return round(self.LICENSE_ACCESS_FEE + (overdue * self.DAILY_LATE_FEE), 2)

    def display_metadata(self) -> str:
        """Return a formatted metadata card for this digital asset."""
        duration_display = (
            f"{self.duration_minutes} min" if self.duration_minutes > 0 else "N/A (Static asset)"
        )
        return (
            f"Category   : {self.ITEM_CATEGORY}\n"
            f"Item ID    : {self.item_id}\n"
            f"Title      : {self.title}\n"
            f"Format     : {self.media_format}\n"
            f"File Size  : {self.file_size_mb:.2f} MB\n"
            f"Duration   : {duration_display}\n"
            f"License    : {self.license_key}\n"
            f"Price      : {self.CURRENCY_SYMBOL}{self.price:.2f}\n"
            f"Status     : {self._format_status_line()}"
        )

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> DigitalMedia:
        """Reconstruct a ``DigitalMedia`` asset from serialized dictionary data."""
        return cls(
            **cls._extract_base_kwargs(payload),
            media_format=payload["media_format"],
            file_size_mb=payload["file_size_mb"],
            duration_minutes=payload.get("duration_minutes", 0),
            license_key=payload.get("license_key", "ENTERPRISE-STD"),
        )

    def to_dict(self) -> dict[str, Any]:
        payload = super().to_dict()
        payload.update(
            {
                "media_format": self.media_format,
                "file_size_mb": self.file_size_mb,
                "duration_minutes": self.duration_minutes,
                "license_key": self.license_key,
            }
        )
        return payload

    @property
    def length_label(self) -> str:
        unit = "min" if self.duration_minutes > 0 else "MB"
        return f"{len(self)} {unit}"

    def __len__(self) -> int:
        if self.duration_minutes > 0:
            return self.duration_minutes
        return max(1, round(self.file_size_mb))

    def __str__(self) -> str:
        base = super().__str__()
        metric = (
            f"{self.duration_minutes} min"
            if self.duration_minutes > 0
            else f"{self.file_size_mb:.1f} MB"
        )
        return f"{base} | [{self.media_format}, {metric}]"

    def __repr__(self) -> str:
        return (
            f"DigitalMedia(item_id={self.item_id!r}, title={self.title!r}, price={self.price!r}, "
            f"media_format={self.media_format!r}, file_size_mb={self.file_size_mb!r}, "
            f"duration_minutes={self.duration_minutes!r}, license_key={self.license_key!r}, "
            f"borrow_date={self.borrow_date!r}, borrower={self.borrower!r})"
        )


# ---------------------------------------------------------------------------
# Polymorphic Factory / Deserialization Registry
# ---------------------------------------------------------------------------

_ITEM_TYPE_REGISTRY: dict[str, type[LibraryItem]] = {
    Book.ITEM_CATEGORY: Book,
    Magazine.ITEM_CATEGORY: Magazine,
    DigitalMedia.ITEM_CATEGORY: DigitalMedia,
}


def item_from_dict(payload: dict[str, Any]) -> LibraryItem:
    """Instantiate the appropriate ``LibraryItem`` subclass polymorphically."""
    if not isinstance(payload, dict):
        raise ValidationError(f"Expected dict payload, got {type(payload).__name__}.")
    raw_type = payload.get("type")
    if not isinstance(raw_type, str) or raw_type not in _ITEM_TYPE_REGISTRY:
        raise ValidationError(f"Unsupported or missing item type: {raw_type!r}.")
    try:
        return _ITEM_TYPE_REGISTRY[raw_type].from_dict(payload)
    except KeyError as exc:
        raise ValidationError(
            f"Missing required field {exc.args[0]!r} for item type {raw_type!r}."
        ) from exc
