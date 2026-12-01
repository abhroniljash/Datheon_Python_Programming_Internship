"""Unit tests for the modular Hangman console game."""

from __future__ import annotations

import random
import tempfile
import unittest
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import hangman


class TestWordLoadingAndSelection(unittest.TestCase):
    def test_load_words_reads_valid_entries_and_filters_short_or_non_alpha(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            word_file = Path(tmpdir) / "words.txt"
            word_file.write_text(
                "cat\npython\nPYTHON\nhello123\nworld\n  banana \n\n",
                encoding="utf-8",
            )
            words = hangman.load_words(word_file, min_length=4)
            self.assertEqual(words, ["PYTHON", "WORLD", "BANANA"])

    def test_load_words_falls_back_when_file_missing(self) -> None:
        missing = Path("non_existent_words_file_12345.txt")
        words = hangman.load_words(missing)
        self.assertTrue(len(words) > 0)
        self.assertIn("PYTHON", words)

    def test_choose_secret_word_respects_difficulty(self) -> None:
        sample = ["FOUR", "APPLE", "ORANGE", "ELEPHANT", "ALGORITHM"]
        rng = random.Random(42)

        easy = hangman.choose_secret_word(sample, difficulty="easy", rng=rng)
        self.assertIn(len(easy), (4, 5))

        medium = hangman.choose_secret_word(sample, difficulty="medium", rng=rng)
        self.assertTrue(6 <= len(medium) <= 8)

        hard = hangman.choose_secret_word(sample, difficulty="hard", rng=rng)
        self.assertGreaterEqual(len(hard), 9)

    def test_choose_secret_word_raises_on_empty_list(self) -> None:
        with self.assertRaises(ValueError):
            hangman.choose_secret_word([])


class TestMaskingAndValidation(unittest.TestCase):
    def test_format_masked_word_matches_expected_format(self) -> None:
        masked = hangman.format_masked_word("DATHEON", {"A", "H", "E", "O", "N"})
        self.assertEqual(masked, "_ A _ H E O N")
        self.assertEqual(
            hangman.format_masked_word("PANTHEON", {"A", "N"}),
            "_ A N _ _ _ _ N",
        )

    def test_validate_guess_rejects_invalid_and_duplicate_inputs(self) -> None:
        guessed = {"A", "Z"}

        ok, token, msg = hangman.validate_guess("", guessed)
        self.assertFalse(ok)
        self.assertEqual(token, "")
        self.assertIn("enter a letter", msg.lower())

        ok, token, msg = hangman.validate_guess("ab", guessed)
        self.assertFalse(ok)
        self.assertIn("single letter", msg.lower())

        ok, token, msg = hangman.validate_guess("1", guessed)
        self.assertFalse(ok)
        self.assertIn("english letter", msg.lower())

        ok, token, msg = hangman.validate_guess("a", guessed)
        self.assertFalse(ok)
        self.assertEqual(token, "A")
        self.assertIn("no penalty", msg.lower())

        ok, token, msg = hangman.validate_guess("quit", guessed)
        self.assertFalse(ok)
        self.assertEqual(token, "QUIT")

        ok, token, msg = hangman.validate_guess(" b ", guessed)
        self.assertTrue(ok)
        self.assertEqual(token, "B")
        self.assertEqual(msg, "")


class TestGameStateAndPenaltyRules(unittest.TestCase):
    def test_duplicate_guess_does_not_deduct_attempt(self) -> None:
        state = hangman.GameState(secret_word="PYTHON")

        self.assertEqual(hangman.apply_guess(state, "Z"), "wrong")
        self.assertEqual(state.mistakes, 1)
        self.assertEqual(state.attempts_remaining, 5)

        # Repeating wrong guess must not add a second mistake
        self.assertEqual(hangman.apply_guess(state, "z"), "duplicate")
        self.assertEqual(state.mistakes, 1)
        self.assertEqual(state.attempts_remaining, 5)

        # Repeating correct guess must not affect mistakes
        self.assertEqual(hangman.apply_guess(state, "P"), "correct")
        self.assertEqual(hangman.apply_guess(state, "P"), "duplicate")
        self.assertEqual(state.mistakes, 1)

    def test_victory_condition(self) -> None:
        state = hangman.GameState(secret_word="CAT")
        for letter in ("C", "A", "T"):
            hangman.apply_guess(state, letter)
        self.assertTrue(state.is_won)
        self.assertFalse(state.is_lost)
        self.assertTrue(state.is_over)

    def test_defeat_condition_at_six_mistakes(self) -> None:
        state = hangman.GameState(secret_word="CAT")
        for wrong in ("B", "D", "E", "F", "G", "H"):
            hangman.apply_guess(state, wrong)
        self.assertEqual(state.mistakes, 6)
        self.assertEqual(state.attempts_remaining, 0)
        self.assertTrue(state.is_lost)
        self.assertFalse(state.is_won)
        self.assertTrue(state.is_over)

    def test_hangman_stages_cover_all_six_mistakes(self) -> None:
        self.assertEqual(len(hangman.HANGMAN_STAGES), 7)
        for mistakes in range(7):
            art = hangman.get_hangman_art(mistakes)
            self.assertIn("=========", art)


class TestEndToEndConsoleLoop(unittest.TestCase):
    def test_cli_victory_flow(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            word_file = Path(tmpdir) / "words.txt"
            word_file.write_text("PYTHON\n", encoding="utf-8")

            # Guesses include an invalid guess, a wrong guess, a duplicate wrong guess,
            # and all correct letters, followed by 'n' to decline playing again.
            inputs = ["1", "z", "z", "p", "y", "t", "h", "o", "n", "n"]
            stdout = StringIO()
            with patch("builtins.input", side_effect=inputs), patch("sys.stdout", stdout):
                exit_code = hangman.main(
                    ["--difficulty", "classic", "--words", str(word_file), "--no-color", "--no-clear"]
                )

            output = stdout.getvalue()
            self.assertEqual(exit_code, 0)
            self.assertIn("VICTORY! YOU WON!", output)
            self.assertIn("Mistakes Used:    1 / 6", output)
            self.assertIn("Won: 1", output)

    def test_cli_defeat_flow(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            word_file = Path(tmpdir) / "words.txt"
            word_file.write_text("PYTHON\n", encoding="utf-8")

            inputs = ["a", "b", "c", "d", "e", "f", "n"]
            stdout = StringIO()
            with patch("builtins.input", side_effect=inputs), patch("sys.stdout", stdout):
                exit_code = hangman.main(
                    ["--difficulty", "classic", "--words", str(word_file), "--no-color", "--no-clear"]
                )

            output = stdout.getvalue()
            self.assertEqual(exit_code, 0)
            self.assertIn("GAME OVER - DEFEAT", output)
            self.assertIn("The secret word was: PYTHON", output)
            self.assertIn("Lost: 1", output)


if __name__ == "__main__":
    unittest.main()
