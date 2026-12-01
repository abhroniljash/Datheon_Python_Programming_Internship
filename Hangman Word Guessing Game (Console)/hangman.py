#!/usr/bin/env python3
"""Interactive Console Hangman Word Guessing Game.

A modular terminal-based Hangman game where players guess a hidden English word
letter by letter within 6 attempts, complete with ASCII gallows art, duplicate
guess protection, difficulty modes, and clean victory/defeat screens.
"""

from __future__ import annotations

import argparse
import os
import random
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

MAX_MISTAKES = 6
DEFAULT_WORD_LIST_FILE = Path(__file__).with_name("words.txt")

# Built-in fallback word array if words.txt is unavailable.
FALLBACK_WORDS: tuple[str, ...] = (
    "PYTHON",
    "PANTHEON",
    "ALGORITHM",
    "CONSOLE",
    "DEVELOPER",
    "KEYBOARD",
    "TERMINAL",
    "FUNCTION",
    "VARIABLE",
    "MODULAR",
    "STANDARD",
    "LIBRARY",
    "ADVENTURE",
    "MYSTERY",
    "SPECTRUM",
    "HORIZON",
    "GALAXY",
    "CRYSTAL",
    "HARMONY",
    "VICTORY",
    "LANTERN",
    "COMPASS",
    "JOURNEY",
    "PUZZLE",
    "QUARTZ",
    "SHADOW",
    "THUNDER",
    "WHISPER",
    "DIAMOND",
    "ECLIPSE",
)

HANGMAN_STAGES: tuple[str, ...] = (
    r"""
  +---+
  |   |
      |
      |
      |
      |
=========
""".strip("\n"),
    r"""
  +---+
  |   |
  O   |
      |
      |
      |
=========
""".strip("\n"),
    r"""
  +---+
  |   |
  O   |
  |   |
      |
      |
=========
""".strip("\n"),
    r"""
  +---+
  |   |
  O   |
 /|   |
      |
      |
=========
""".strip("\n"),
    r"""
  +---+
  |   |
  O   |
 /|\  |
      |
      |
=========
""".strip("\n"),
    r"""
  +---+
  |   |
  O   |
 /|\  |
 /    |
      |
=========
""".strip("\n"),
    r"""
  +---+
  |   |
  O   |
 /|\  |
 / \  |
      |
=========
""".strip("\n"),
)

DIFFICULTY_RANGES: dict[str, tuple[int, Optional[int]]] = {
    "easy": (4, 5),
    "medium": (6, 8),
    "hard": (9, None),
    "classic": (4, None),
}


@dataclass
class GameState:
    """Tracks the state of a single Hangman round."""

    secret_word: str
    correct_guesses: set[str] = field(default_factory=set)
    wrong_guesses: set[str] = field(default_factory=set)
    max_mistakes: int = MAX_MISTAKES

    @property
    def guessed_letters(self) -> set[str]:
        """Return all letters guessed so far (correct and incorrect)."""
        return self.correct_guesses | self.wrong_guesses

    @property
    def mistakes(self) -> int:
        """Return the number of incorrect guesses made."""
        return len(self.wrong_guesses)

    @property
    def attempts_remaining(self) -> int:
        """Return how many mistakes remain before defeat."""
        return max(0, self.max_mistakes - self.mistakes)

    @property
    def is_won(self) -> bool:
        """Return True when every letter in the secret word has been guessed."""
        return is_word_guessed(self.secret_word, self.correct_guesses)

    @property
    def is_lost(self) -> bool:
        """Return True when the player has reached the maximum mistakes limit."""
        return self.mistakes >= self.max_mistakes

    @property
    def is_over(self) -> bool:
        """Return True if the round has ended in either victory or defeat."""
        return self.is_won or self.is_lost


@dataclass
class SessionStats:
    """Tracks win/loss statistics across multiple rounds in a session."""

    games_played: int = 0
    wins: int = 0
    losses: int = 0
    current_streak: int = 0
    best_streak: int = 0

    def record_result(self, won: bool) -> None:
        """Update session counters after a completed round."""
        self.games_played += 1
        if won:
            self.wins += 1
            self.current_streak += 1
            self.best_streak = max(self.best_streak, self.current_streak)
        else:
            self.losses += 1
            self.current_streak = 0


class Palette:
    """Optional ANSI color helper that degrades cleanly when color is disabled."""

    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled

    def wrap(self, text: str, code: str) -> str:
        """Wrap text in ANSI escape codes if color output is enabled."""
        if not self.enabled:
            return text
        return f"\033[{code}m{text}\033[0m"

    def bold(self, text: str) -> str:
        return self.wrap(text, "1")

    def cyan(self, text: str) -> str:
        return self.wrap(text, "36")

    def green(self, text: str) -> str:
        return self.wrap(text, "32")

    def red(self, text: str) -> str:
        return self.wrap(text, "31")

    def yellow(self, text: str) -> str:
        return self.wrap(text, "33")

    def dim(self, text: str) -> str:
        return self.wrap(text, "2")


def supports_color(disable_color: bool = False) -> bool:
    """Determine whether ANSI color codes should be emitted on stdout."""
    if disable_color or os.environ.get("NO_COLOR"):
        return False
    if not sys.stdout.isatty():
        return False
    if os.name == "nt":
        # Enable Virtual Terminal Processing on Windows 10+ consoles when possible.
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
            mode = ctypes.c_ulong()
            if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                kernel32.SetConsoleMode(handle, mode.value | 0x0004)
                return True
        except Exception:
            return bool(os.environ.get("TERM") or os.environ.get("WT_SESSION"))
    return True


def load_words(
    filepath: Optional[Path] = DEFAULT_WORD_LIST_FILE,
    min_length: int = 4,
    max_length: Optional[int] = None,
) -> list[str]:
    """Load valid alphabetic uppercase words from file, falling back to built-in words.

    Args:
        filepath: Path to a newline-delimited word list file.
        min_length: Minimum acceptable word length.
        max_length: Optional maximum acceptable word length.

    Returns:
        Deduplicated list of uppercase words meeting the length constraints.
    """
    raw_words: Iterable[str] = ()
    if filepath is not None and filepath.is_file():
        with filepath.open("r", encoding="utf-8") as file:
            raw_words = file.read().splitlines()

    filtered = _filter_words(raw_words, min_length=min_length, max_length=max_length)
    if filtered:
        return filtered

    fallback_filtered = _filter_words(
        FALLBACK_WORDS, min_length=min_length, max_length=max_length
    )
    return fallback_filtered or list(FALLBACK_WORDS)


def _filter_words(
    words: Iterable[str],
    min_length: int = 4,
    max_length: Optional[int] = None,
) -> list[str]:
    """Normalize, deduplicate, and filter alphabetic words by length."""
    seen: set[str] = set()
    result: list[str] = []
    for entry in words:
        cleaned = entry.strip().upper()
        if not cleaned or not cleaned.isalpha():
            continue
        if len(cleaned) < min_length:
            continue
        if max_length is not None and len(cleaned) > max_length:
            continue
        if cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return result


def choose_secret_word(
    words: list[str],
    difficulty: str = "classic",
    rng: Optional[random.Random] = None,
) -> str:
    """Select a secret word using random.choice() filtered by difficulty.

    Args:
        words: Pool of candidate uppercase words.
        difficulty: One of 'easy', 'medium', 'hard', or 'classic'.
        rng: Optional random.Random instance (defaults to standard random module).

    Returns:
        A randomly selected uppercase secret word.

    Raises:
        ValueError: If words is empty or difficulty is unknown.
    """
    if not words:
        raise ValueError("Word list cannot be empty.")

    normalized_difficulty = difficulty.lower()
    if normalized_difficulty not in DIFFICULTY_RANGES:
        raise ValueError(f"Unknown difficulty: {difficulty}")

    min_len, max_len = DIFFICULTY_RANGES[normalized_difficulty]
    pool = _filter_words(words, min_length=min_len, max_length=max_len)
    if not pool:
        pool = words

    chooser = rng.choice if rng is not None else random.choice
    return chooser(pool)


def format_masked_word(secret_word: str, correct_guesses: set[str]) -> str:
    """Return the spaced masked representation of the word (e.g. '_ A _ H E O N')."""
    normalized_word = secret_word.upper()
    normalized_guesses = {letter.upper() for letter in correct_guesses}
    return " ".join(
        letter if letter in normalized_guesses else "_" for letter in normalized_word
    )


def is_word_guessed(secret_word: str, correct_guesses: set[str]) -> bool:
    """Return True if all unique letters of secret_word are in correct_guesses."""
    normalized_word = secret_word.upper()
    normalized_guesses = {letter.upper() for letter in correct_guesses}
    return bool(normalized_word) and set(normalized_word).issubset(normalized_guesses)


def validate_guess(
    raw_input: str, guessed_letters: set[str]
) -> tuple[bool, str, str]:
    """Validate player input for a single-letter guess.

    Returns:
        Tuple of (is_valid, normalized_letter_or_command, feedback_message).
        When is_valid is False, no attempt should be deducted.
    """
    cleaned = raw_input.strip().upper()
    if not cleaned:
        return False, "", "Please enter a letter (A-Z)."

    if cleaned in {"QUIT", "EXIT"}:
        return False, "QUIT", "Exiting current game."

    if len(cleaned) != 1:
        return False, "", "Please enter only a single letter (A-Z)."

    if not cleaned.isalpha() or not ("A" <= cleaned <= "Z"):
        return False, "", "Invalid character. Please enter an English letter (A-Z)."

    normalized_guessed = {letter.upper() for letter in guessed_letters}
    if cleaned in normalized_guessed:
        return (
            False,
            cleaned,
            f"You already guessed '{cleaned}'. Try another letter (no penalty).",
        )

    return True, cleaned, ""


def apply_guess(state: GameState, letter: str) -> str:
    """Apply a single validated uppercase letter to GameState.

    Returns:
        One of 'duplicate', 'correct', or 'wrong'.
    """
    normalized = letter.strip().upper()
    if normalized in state.guessed_letters:
        return "duplicate"

    if normalized in state.secret_word:
        state.correct_guesses.add(normalized)
        return "correct"

    state.wrong_guesses.add(normalized)
    return "wrong"


def get_hangman_art(mistakes: int) -> str:
    """Return the ASCII gallows art corresponding to the mistake count."""
    clamped = max(0, min(mistakes, len(HANGMAN_STAGES) - 1))
    return HANGMAN_STAGES[clamped]


def clear_screen(enabled: bool) -> None:
    """Clear the terminal screen when running interactively."""
    if not enabled or not sys.stdout.isatty():
        return
    os.system("cls" if os.name == "nt" else "clear")


def render_game_screen(
    state: GameState,
    palette: Palette,
    status_message: str = "",
    status_kind: str = "info",
    difficulty: str = "classic",
) -> str:
    """Build the main in-game terminal view."""
    art = get_hangman_art(state.mistakes)
    if state.mistakes >= state.max_mistakes - 1:
        art_rendered = palette.red(art)
    elif state.mistakes >= 3:
        art_rendered = palette.yellow(art)
    else:
        art_rendered = palette.cyan(art)

    masked = format_masked_word(state.secret_word, state.correct_guesses)
    wrong_list = " ".join(sorted(state.wrong_guesses)) or "None"
    guessed_list = " ".join(sorted(state.guessed_letters)) or "None"

    attempts_label = f"{state.attempts_remaining} / {state.max_mistakes}"
    if state.attempts_remaining <= 2:
        attempts_colored = palette.red(attempts_label)
    else:
        attempts_colored = palette.green(attempts_label)

    lines = [
        palette.bold("=" * 48),
        palette.bold("           HANGMAN WORD GUESSING GAME"),
        palette.bold("=" * 48),
        palette.dim(f"Mode: {difficulty.title()}  |  Word Length: {len(state.secret_word)}  |  Type 'quit' to exit"),
        "",
        art_rendered,
        "",
        f"Word:             {palette.bold(masked)}",
        f"Attempts Left:    {attempts_colored}",
        f"Wrong Letters:    {palette.red(wrong_list) if state.wrong_guesses else palette.dim(wrong_list)}",
        f"Guessed Letters:  {palette.dim(guessed_list)}",
    ]

    if status_message:
        lines.append("")
        if status_kind == "success":
            lines.append(palette.green(f">> {status_message}"))
        elif status_kind == "error":
            lines.append(palette.red(f">> {status_message}"))
        elif status_kind == "warning":
            lines.append(palette.yellow(f">> {status_message}"))
        else:
            lines.append(palette.cyan(f">> {status_message}"))

    return "\n".join(lines)


def render_end_screen(
    state: GameState, stats: SessionStats, palette: Palette
) -> str:
    """Build a clean victory or defeat summary screen."""
    art = get_hangman_art(state.mistakes)
    masked = format_masked_word(state.secret_word, set(state.secret_word))

    if state.is_won:
        banner = palette.green(
            "\n".join(
                [
                    "*" * 48,
                    "                 VICTORY! YOU WON!",
                    "*" * 48,
                ]
            )
        )
        summary = palette.green(
            f"You guessed '{state.secret_word}' with {state.attempts_remaining} attempt(s) left!"
        )
        art_rendered = palette.green(art)
    else:
        banner = palette.red(
            "\n".join(
                [
                    "!" * 48,
                    "                GAME OVER - DEFEAT",
                    "!" * 48,
                ]
            )
        )
        summary = palette.red(
            f"Out of attempts! The secret word was: {state.secret_word}"
        )
        art_rendered = palette.red(art)

    lines = [
        banner,
        "",
        art_rendered,
        "",
        f"Secret Word:      {palette.bold(masked)}",
        summary,
        f"Mistakes Used:    {state.mistakes} / {state.max_mistakes}",
        f"Guessed Letters:  {' '.join(sorted(state.guessed_letters)) or 'None'}",
        "",
        palette.bold("--- Session Scoreboard ---"),
        (
            f"Played: {stats.games_played}  |  "
            f"Won: {palette.green(str(stats.wins))}  |  "
            f"Lost: {palette.red(str(stats.losses))}  |  "
            f"Streak: {palette.cyan(str(stats.current_streak))} "
            f"(Best: {stats.best_streak})"
        ),
    ]
    return "\n".join(lines)


def prompt_difficulty(palette: Palette) -> str:
    """Prompt the user to select a difficulty mode at startup."""
    print(palette.bold("=" * 48))
    print(palette.bold("     WELCOME TO HANGMAN WORD GUESSING GAME"))
    print(palette.bold("=" * 48))
    print("Choose a difficulty level:")
    print("  [1] Easy    (4-5 letter words)")
    print("  [2] Medium  (6-8 letter words)")
    print("  [3] Hard    (9+ letter words)")
    print("  [4] Classic (All words, default)")
    print()

    mapping = {
        "": "classic",
        "1": "easy",
        "easy": "easy",
        "2": "medium",
        "medium": "medium",
        "3": "hard",
        "hard": "hard",
        "4": "classic",
        "classic": "classic",
    }

    while True:
        choice = input("Select mode [1-4] (Press Enter for Classic): ").strip().lower()
        if choice in mapping:
            return mapping[choice]
        print(palette.yellow("Invalid choice. Please enter 1, 2, 3, 4, or press Enter."))


def play_round(
    words: list[str],
    difficulty: str,
    stats: SessionStats,
    palette: Palette,
    allow_clear: bool = True,
) -> bool:
    """Run one complete interactive round of Hangman.

    Returns:
        True if the round completed normally, False if the user chose to quit early.
    """
    secret_word = choose_secret_word(words, difficulty=difficulty)
    state = GameState(secret_word=secret_word)
    status_message = "Guess a letter to begin!"
    status_kind = "info"

    while not state.is_over:
        clear_screen(allow_clear)
        print(
            render_game_screen(
                state,
                palette=palette,
                status_message=status_message,
                status_kind=status_kind,
                difficulty=difficulty,
            )
        )
        print()

        raw = input("Enter your guess (A-Z): ")
        is_valid, token, feedback = validate_guess(raw, state.guessed_letters)
        if token == "QUIT":
            print(palette.cyan(f"\nRound ended early. The word was: {state.secret_word}"))
            return False

        if not is_valid:
            status_message = feedback
            status_kind = "warning"
            continue

        outcome = apply_guess(state, token)
        if outcome == "correct":
            occurrences = state.secret_word.count(token)
            noun = "time" if occurrences == 1 else "times"
            status_message = f"Nice! '{token}' is in the word ({occurrences} {noun})."
            status_kind = "success"
        elif outcome == "wrong":
            status_message = (
                f"Sorry, '{token}' is not in the word. "
                f"{state.attempts_remaining} attempt(s) remaining."
            )
            status_kind = "error"
        else:
            status_message = f"You already guessed '{token}' (no penalty)."
            status_kind = "warning"

    stats.record_result(state.is_won)
    clear_screen(allow_clear)
    print(render_end_screen(state, stats=stats, palette=palette))
    return True


def prompt_play_again() -> bool:
    """Ask the user whether they would like to play another round."""
    while True:
        answer = input("\nPlay again? (y/N): ").strip().lower()
        if answer in {"y", "yes"}:
            return True
        if answer in {"n", "no", ""}:
            return False
        print("Please enter 'y' for yes or 'n' for no.")


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    """Parse optional CLI arguments for running Hangman."""
    parser = argparse.ArgumentParser(
        description="Interactive console Hangman word guessing game."
    )
    parser.add_argument(
        "-d",
        "--difficulty",
        choices=tuple(DIFFICULTY_RANGES.keys()),
        default=None,
        help="Skip menu and use a specific difficulty (easy, medium, hard, classic).",
    )
    parser.add_argument(
        "-w",
        "--words",
        type=Path,
        default=DEFAULT_WORD_LIST_FILE,
        help="Path to custom newline-delimited word list file.",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI color formatting.",
    )
    parser.add_argument(
        "--no-clear",
        action="store_true",
        help="Do not clear the terminal between turns.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    """Main entrypoint for the Hangman console game."""
    args = parse_args(argv)
    palette = Palette(enabled=supports_color(disable_color=args.no_color))
    allow_clear = not args.no_clear
    words = load_words(args.words)
    stats = SessionStats()

    try:
        clear_screen(allow_clear)
        difficulty = args.difficulty or prompt_difficulty(palette)

        while True:
            completed = play_round(
                words=words,
                difficulty=difficulty,
                stats=stats,
                palette=palette,
                allow_clear=allow_clear,
            )
            if not completed:
                break
            if not prompt_play_again():
                break

        print(palette.cyan("\nThanks for playing Hangman! Goodbye."))
        return 0
    except (KeyboardInterrupt, EOFError):
        print(palette.cyan("\n\nGame interrupted. Thanks for playing Hangman!"))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
