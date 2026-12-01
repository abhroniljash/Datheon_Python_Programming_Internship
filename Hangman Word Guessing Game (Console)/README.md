# Hangman Word Guessing Game (Console)

A modular, interactive terminal-based Hangman game written in Python 3 using only the Python Standard Library.

## Features

- **7-Stage ASCII Gallows Art**: Visual gallows updates cleanly with each mistake (up to 6 mistakes allowed).
- **Curated English Word List**: Loads words from `words.txt` using `random.choice()` (with a built-in fallback list if `words.txt` is not present).
- **Masked Word Display**: Tracks correctly guessed letters in a `set` and renders a masked word (e.g., `_ A _ H E O N`).
- **Duplicate Guess Protection**: Re-entering a previously guessed letter warns the player without deducting an attempt.
- **Input Validation**: Rejects numbers, symbols, empty input, and multi-letter entries with helpful feedback and zero penalty.
- **Difficulty Modes**: Choose Easy (4–5 letters), Medium (6–8 letters), Hard (9+ letters), or Classic (all 4+ letter words).
- **Clean Victory & Defeat Screens**: Displays the revealed word, mistake summary, guessed letters, and a session scoreboard (games played, wins, losses, and win streak).

## Project Structure

```text
.
├── hangman.py       # Executable modular console game
├── words.txt        # Curated English word list
├── test_hangman.py  # Unit and end-to-end console tests
└── README.md        # Project documentation
```

## Requirements

- Python 3.9+ (uses only the standard library: `argparse`, `dataclasses`, `os`, `pathlib`, `random`, `sys`, `typing`)

## How to Run

Start the interactive game:

```bash
python hangman.py
```

Optional CLI flags:

```bash
python hangman.py --difficulty medium
python hangman.py --words words.txt --no-color --no-clear
```

## Running Tests

```bash
python -m unittest -v test_hangman.py
```
