# Datheon Python Programming Internship

A collection of five modular Python 3 command-line applications and automated `unittest` suites built during the **Datheon Python Programming Internship**. Each project focuses on practical software engineering fundamentals—progressing from console game logic and CSV financial reporting to filesystem automation, rule-based conversational parsing, and object-oriented system architecture.

Every project runs out of the box using only the **Python 3 Standard Library** (`Stock Portfolio Performance Tracker` also supports optional `requests` and `yfinance` packages for live market price lookups).

---

## Projects Overview

| # | Project | Focus Areas | Entry Point | Test Command |
| :-: | :--- | :--- | :--- | :--- |
| 1 | [Hangman Word Guessing Game (Console)](./Hangman%20Word%20Guessing%20Game%20(Console)/README.md) | Console game loop, `set` letter tracking, input validation, difficulty modes, ASCII art | `hangman.py` | `python -m unittest -v test_hangman.py` |
| 2 | [Stock Portfolio Performance Tracker](./Stock%20Portfolio%20Performance%20Tracker/README.md) | Weighted-average cost basis, S&P 500 CSV enrichment, live/offline price lookup, `csv.DictWriter` logs | `portfolio.py` | `python -m unittest discover -v` |
| 3 | [Automated File Organizer & Cleanup Utility](./Automated%20File%20Organizer%20&%20Cleanup%20Utility/README.md) | `os.scandir()`, `pathlib`, `shutil.move()`, collision resolution, dry-run & recursive cleanup, `logging` | `organizer.py` | `python -m unittest -v test_organizer.py` |
| 4 | [Rule-Based Interactive Terminal Assistant](./Rule-Based%20Interactive%20Terminal%20Assistant/README.md) | JSON FAQ schema validation, `re` normalization & keyword extraction, multi-intent matching, state machine | `chatbot.py` | `python -m unittest discover -s tests -v` |
| 5 | [Enterprise Smart Inventory & Asset System](./Enterprise%20Smart%20Inventory%20&%20Asset%20System/README.md) | OOP (`abc.ABC`, cooperative mixin MRO, `@property` encapsulation, frozen `dataclass`), generators, JSON I/O | `main.py` | `python -m unittest discover -s tests -v` |

---

## Repository Structure

```text
Datheon_Python_Programming_Internship/
├── Hangman Word Guessing Game (Console)/
│   ├── hangman.py
│   ├── words.txt
│   ├── test_hangman.py
│   └── README.md
├── Stock Portfolio Performance Tracker/
│   ├── portfolio.py
│   ├── sp500_tickers.csv
│   ├── sample_prices.csv
│   ├── portfolio_summary.csv
│   ├── requirements.txt
│   ├── test_portfolio.py
│   └── README.md
├── Automated File Organizer & Cleanup Utility/
│   ├── organizer.py
│   ├── test_organizer.py
│   └── README.md
├── Rule-Based Interactive Terminal Assistant/
│   ├── chatbot.py
│   ├── faq_dataset.json
│   ├── tests/
│   │   └── test_chatbot.py
│   ├── .gitignore
│   └── README.md
├── Enterprise Smart Inventory & Asset System/
│   ├── models.py
│   ├── inventory.py
│   ├── main.py
│   ├── pyproject.toml
│   ├── data/
│   │   └── sample_inventory.json
│   ├── tests/
│   │   ├── __init__.py
│   │   ├── test_models.py
│   │   ├── test_inventory.py
│   │   └── test_cli.py
│   ├── .gitignore
│   └── README.md
└── README.md
```

---

## Prerequisites & Setup

- **Python**: **3.10+** (verified on Python 3.13)
- **Required dependencies**: None — all five projects run on the Python Standard Library.
- **Optional dependencies** (only for live market lookups in Project 2):

```bash
git clone https://github.com/abhroniljash/Datheon_Python_Programming_Internship.git
cd Datheon_Python_Programming_Internship

# Optional: install live price lookup packages for Stock Portfolio Performance Tracker
pip install -r "Stock Portfolio Performance Tracker/requirements.txt"
```

---

## Project Details

### 1. [Hangman Word Guessing Game (Console)](./Hangman%20Word%20Guessing%20Game%20(Console)/README.md)

A modular terminal Hangman game allowing up to 6 mistakes with 7-stage ASCII gallows art, curated word loading from `words.txt` (with a built-in fallback list), duplicate-guess protection, input validation, difficulty selection (`easy`, `medium`, `hard`, `classic`), and session scoreboard tracking.

```bash
cd "Hangman Word Guessing Game (Console)"
python hangman.py
python hangman.py --difficulty medium
python hangman.py --words words.txt --no-color --no-clear
```

### 2. [Stock Portfolio Performance Tracker](./Stock%20Portfolio%20Performance%20Tracker/README.md)

A command-line investment valuation tool that tracks holdings with weighted-average cost basis, validates and enriches symbols against `sp500_tickers.csv`, resolves current prices via live market lookup (`yfinance`, Yahoo Finance chart API, Stooq), offline CSV (`sample_prices.csv` or `--prices-csv`), or manual input, prints a formatted performance summary, and exports results to `portfolio_summary.csv`.

```bash
cd "Stock Portfolio Performance Tracker"
python portfolio.py
python portfolio.py --demo --offline
python portfolio.py --holding AAPL:195:10 --holding MSFT:410:5 --holding NVDA:118.5:15
```

### 3. [Automated File Organizer & Cleanup Utility](./Automated%20File%20Organizer%20&%20Cleanup%20Utility/README.md)

An autonomous filesystem utility built with `os.scandir()`, `pathlib`, `shutil.move()`, and `logging` that categorizes files into `Documents`, `Images`, `Videos`, `Archives`, `Code` (and optionally `Others`), resolves filename collisions (`filename (1).ext`), handles `PermissionError` / `OSError` gracefully, and supports `--dry-run`, `--recursive`, and `--cleanup-empty` modes.

```bash
cd "Automated File Organizer & Cleanup Utility"
python organizer.py "path/to/target_dir" --recursive --dry-run
python organizer.py "path/to/target_dir" -r --include-others --cleanup-empty --log-file organizer.log
```

### 4. [Rule-Based Interactive Terminal Assistant](./Rule-Based%20Interactive%20Terminal%20Assistant/README.md)

A zero-dependency terminal chatbot featuring JSON FAQ loading (`faq_dataset.json`) with schema validation and fallback defaults, regex text normalization and keyword extraction, multi-intent clause handling in a single utterance, state management (`greeting -> intent_identification -> resolution -> exit`), and near-miss suggestions for low-confidence queries.

```bash
cd "Rule-Based Interactive Terminal Assistant"
python chatbot.py
python chatbot.py --show-state
```

### 5. [Enterprise Smart Inventory & Asset System](./Enterprise%20Smart%20Inventory%20&%20Asset%20System/README.md)

An object-oriented asset and circulation management system modeled on Python's official [Classes Tutorial](https://docs.python.org/3/tutorial/classes.html). Implements `LibraryItem(AuditableMixin, ABC)` (aliased as `Item`), concrete subclasses (`Book`, `Magazine`, `DigitalMedia`) with polymorphic loan windows and overdue fees, name-mangled backing state behind validated `@property` accessors, frozen `@dataclass` audit records, lazy generator filters on `Manager`, JSON persistence, and an interactive CLI plus `--demo` showcase.

```bash
cd "Enterprise Smart Inventory & Asset System"
python main.py --demo
python main.py
python main.py --fresh
```

---

## Running Tests

Each project ships with a standalone `unittest` suite. Run tests from inside each project folder:

```bash
# 1. Hangman Word Guessing Game (Console)
python -m unittest -v test_hangman.py

# 2. Stock Portfolio Performance Tracker
python -m unittest discover -v

# 3. Automated File Organizer & Cleanup Utility
python -m unittest -v test_organizer.py

# 4. Rule-Based Interactive Terminal Assistant
python -m unittest discover -s tests -v

# 5. Enterprise Smart Inventory & Asset System
python -m unittest discover -s tests -v
```
