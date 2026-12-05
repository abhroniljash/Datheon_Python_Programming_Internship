# Enterprise Smart Inventory & Asset System

A production-ready, zero-dependency Python 3 Object-Oriented Programming (OOP) system for tracking physical and digital enterprise assets, circulation lifecycles, polymorphic fee calculations, and tabular audit reporting.

Designed explicitly around the architectural guidance and conventions of Python's official **[Classes Tutorial (`docs.python.org/3/tutorial/classes.html`)](https://docs.python.org/3/tutorial/classes.html)**.

---

## Project Structure

```text
Enterprise Smart Inventory & Asset System/
├── models.py                  # Domain abstractions, ABCs, Mixin, concrete asset subclasses & dunders
├── inventory.py               # Manager class: circulation, iterators/generators, JSON I/O, audit tables
├── main.py                    # Interactive terminal CLI & --demo OOP showcase
├── data/
│   └── sample_inventory.json  # Pre-populated enterprise catalog for immediate exploration
├── tests/
│   ├── test_models.py         # Abstraction, encapsulation, validation, polymorphism & dunder tests
│   ├── test_inventory.py      # Manager CRUD, fees, generators, tabular reports & persistence tests
│   └── test_cli.py            # CLI menu flow & --demo integration tests
├── pyproject.toml
└── README.md
```

---

## Alignment with Python Official Classes Guide (`classes.html`)

| Tutorial Section | Principle Applied | Implementation in Project |
| :--- | :--- | :--- |
| **9.2 Scopes & Namespaces** | Explicit module boundaries and zero shared mutable globals | Explicit `__all__` exports in `models.py`, `inventory.py`, and `main.py`. |
| **9.3.5 Class vs. Instance Variables** | Never share mutable containers as class variables | Class variables (`DEFAULT_LOAN_DAYS`, `DAILY_LATE_FEE`, `ITEM_CATEGORY`) store immutable constants; `_items`, `_audit_logs`, and `_lifecycle_events` are created fresh inside `__init__`. |
| **9.4 Random Remarks** | Data attributes override method attributes with the same name | Methods consistently use **verbs** (`calculate_fee`, `display_metadata`, `checkout`, `mark_returned`, `generate_audit_report`); properties and backing fields use **nouns** (`price`, `borrow_date`, `title`, `borrower`). |
| **9.5 & 9.5.1 Inheritance & Multiple Inheritance** | Clean specialization, `super()`, `isinstance()`, `issubclass()`, cooperative MRO | `LibraryItem(AuditableMixin, ABC)` (aliased as `Item`) uses cooperative `super().__init__()`; `Book`, `Magazine`, and `DigitalMedia` extend `to_dict()` via `super().to_dict()` and override polymorphic contracts. |
| **9.6 Private Variables** | `_` internal convention and `__` name mangling | `_` prefixes internal helpers (`_validate_numeric`, `_format_table`); `__` prefixes core state (`__price`, `__borrow_date`, `__borrower`, `__item_id`) behind validated `@property` getters and setters. |
| **9.7 Odds and Ends** | Lightweight structured record objects | `@dataclass(frozen=True, slots=True)` `AuditRecord` captures immutable transaction logs. |
| **9.8 – 9.10 Iterators & Generators** | Container iteration, `yield` generators, generator expressions | `Manager` implements `__iter__`, lazy filtering generators (`iter_available`, `iter_borrowed`, `iter_overdue`, `iter_by_type`), and generator expressions for total catalog valuation and fees. |

---

## Domain Model & Fee Rules

- **`LibraryItem` (aliased as `Item`)**: Abstract Base Class (`abc.ABC`) declaring `@abstractmethod` contracts for `calculate_fee()`, `display_metadata()`, `from_dict()`, and `__len__()`.
- **`Book`**: 14-day loan window, **$1.50/day** overdue fee. `len(book)` returns `page_count`.
- **`Magazine`**: 7-day loan window, **$2.00/day** overdue fee. `len(magazine)` returns `page_count`.
- **`DigitalMedia`**: 10-day loan window, **$1.99** flat digital access/DRM fee while borrowed plus **$2.50/day** overdue fee. `len(media)` returns `duration_minutes` (if timed) or rounded `file_size_mb`.

---

## Quick Start

### 1. Run the Automated OOP & Audit Showcase

```bash
python main.py --demo
```

Or run the standalone `inventory.py` module directly:

```bash
python inventory.py
```

### 2. Launch the Interactive CLI Application

Loads `data/sample_inventory.json` automatically on first launch (saving user changes to `data/inventory.json`):

```bash
python main.py
```

Optional CLI flags:
- `python main.py --fresh` — Start with an empty catalog.
- `python main.py --file path/to/custom.json` — Load and persist to a custom JSON file.

### 3. Run the Unit & Integration Test Suite

```bash
python -m unittest discover -s tests -v
```
