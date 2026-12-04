"""Unit tests for the Rule-Based Interactive Terminal Assistant."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from chatbot import (
    ConversationState,
    DEFAULT_DATASET,
    DEFAULT_DATASET_PATH,
    DatasetError,
    RuleBasedChatbot,
    extract_keywords,
    load_faq_dataset,
    normalize_text,
    run_cli,
)


class NormalizationTests(unittest.TestCase):
    def test_normalize_text_lowercases_strips_and_collapses_spaces(self) -> None:
        self.assertEqual(
            normalize_text("   HeLLo   THERE\t\n  World!  "),
            "hello there world!",
        )

    def test_normalize_text_rejects_non_string(self) -> None:
        with self.assertRaises(TypeError):
            normalize_text(123)  # type: ignore[arg-type]

    def test_extract_keywords_removes_stopwords_and_duplicates(self) -> None:
        keywords = extract_keywords("What are your hours of operation and hours?")
        self.assertEqual(keywords, ["hours", "operation"])


class DatasetLoadingTests(unittest.TestCase):
    def test_default_dataset_file_loads_cleanly(self) -> None:
        dataset, warning = load_faq_dataset(DEFAULT_DATASET_PATH, fallback_to_default=False)
        self.assertIsNone(warning)
        self.assertIn("greetings", dataset)
        self.assertGreaterEqual(len(dataset["faqs"]), 3)

    def test_missing_dataset_falls_back_with_warning(self) -> None:
        dataset, warning = load_faq_dataset("non_existent_faq.json", fallback_to_default=True)
        self.assertIsNotNone(warning)
        self.assertEqual(len(dataset["faqs"]), len(DEFAULT_DATASET["faqs"]))

    def test_missing_dataset_raises_in_strict_mode(self) -> None:
        with self.assertRaises(DatasetError):
            load_faq_dataset("non_existent_faq.json", fallback_to_default=False)

    def test_malformed_json_raises_in_strict_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            bad_file = Path(tmp_dir) / "bad.json"
            bad_file.write_text("{not valid json", encoding="utf-8")
            with self.assertRaises(DatasetError):
                load_faq_dataset(bad_file, fallback_to_default=False)

    def test_invalid_schema_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            bad_schema = Path(tmp_dir) / "schema.json"
            bad_schema.write_text(json.dumps({"greetings": [], "faqs": []}), encoding="utf-8")
            with self.assertRaises(DatasetError):
                load_faq_dataset(bad_schema, fallback_to_default=False)


class ChatbotBehaviorTests(unittest.TestCase):
    def setUp(self) -> None:
        dataset, _ = load_faq_dataset(DEFAULT_DATASET_PATH)
        self.bot = RuleBasedChatbot(dataset)

    def test_state_lifecycle_greeting_to_resolution_to_exit(self) -> None:
        self.assertEqual(self.bot.state, ConversationState.GREETING)

        greet_turn = self.bot.process_input("Good morning!")
        self.assertEqual(greet_turn.state, ConversationState.INTENT_IDENTIFICATION)
        self.assertFalse(greet_turn.should_exit)
        self.assertIn("Hello!", greet_turn.reply)

        faq_turn = self.bot.process_input("What are your hours of operation?")
        self.assertEqual(faq_turn.state, ConversationState.RESOLUTION)
        self.assertIn("9:00 AM to 6:00 PM IST", faq_turn.reply)

        exit_turn = self.bot.process_input("bye")
        self.assertEqual(exit_turn.state, ConversationState.EXIT)
        self.assertTrue(exit_turn.should_exit)
        self.assertIn("Goodbye!", exit_turn.reply)

    def test_greeting_word_boundary_does_not_match_substrings(self) -> None:
        turn = self.bot.process_input("which widget is this?")
        intent_ids = [match.intent_id for match in turn.matched_intents]
        self.assertNotIn("greeting", intent_ids)
        self.assertTrue(turn.is_fallback)

    def test_multi_intent_greeting_and_multiple_faqs(self) -> None:
        turn = self.bot.process_input(
            "Hi! What are your business hours, how do I submit my internship project, "
            "and when will I receive my certificate?"
        )
        intent_ids = {match.intent_id for match in turn.matched_intents}
        self.assertEqual(
            intent_ids,
            {"greeting", "business_hours", "project_submission", "certificate_info"},
        )
        self.assertEqual(turn.state, ConversationState.RESOLUTION)
        self.assertIn("9:00 AM to 6:00 PM IST", turn.reply)
        self.assertIn("Student Workspace", turn.reply)
        self.assertIn("3-5 business days", turn.reply)

    def test_multi_intent_faq_with_exit(self) -> None:
        turn = self.bot.process_input("When will I get my certificate? Thanks, quit")
        intent_ids = {match.intent_id for match in turn.matched_intents}
        self.assertIn("certificate_info", intent_ids)
        self.assertIn("gratitude", intent_ids)
        self.assertIn("exit", intent_ids)
        self.assertTrue(turn.should_exit)
        self.assertEqual(turn.state, ConversationState.EXIT)
        self.assertIn("3-5 business days", turn.reply)
        self.assertIn("Goodbye!", turn.reply)

    def test_dynamic_custom_faq_matching_from_json(self) -> None:
        custom_dataset = {
            "greetings": ["hello", "hi"],
            "faqs": [
                {
                    "question": "How do I reset my account password?",
                    "answer": "Click 'Forgot Password' on the login portal to receive a reset link.",
                },
                {
                    "question": "What is the internship duration?",
                    "answer": "The internship runs for 8 weeks.",
                },
            ],
        }
        custom_bot = RuleBasedChatbot(custom_dataset)
        turn = custom_bot.process_input("How do I reset my password and what is the internship duration?")
        self.assertIn("Forgot Password", turn.reply)
        self.assertIn("8 weeks", turn.reply)

    def test_low_confidence_fallback_and_near_miss_suggestion(self) -> None:
        first_fallback = self.bot.process_input("Tell me a joke about space penguins")
        self.assertTrue(first_fallback.is_fallback)
        self.assertEqual(first_fallback.state, ConversationState.INTENT_IDENTIFICATION)

        near_miss = self.bot.process_input("Tell me about certificate")
        self.assertFalse(near_miss.is_fallback)

        weak_near_miss = self.bot.process_input("When does review happen?")
        self.assertTrue(weak_near_miss.is_fallback)

        third_fallback = self.bot.process_input("completely unknown xyzzy query")
        self.assertTrue(third_fallback.is_fallback)
        self.assertIn("Commands:", third_fallback.reply)

    def test_empty_and_punctuation_input_handled_gracefully(self) -> None:
        empty_turn = self.bot.process_input("   ")
        self.assertIn("Please enter a question", empty_turn.reply)
        self.assertEqual(self.bot.state, ConversationState.GREETING)

        punct_turn = self.bot.process_input("???!!!")
        self.assertIn("Please enter a question", punct_turn.reply)

    def test_help_and_all_exit_commands(self) -> None:
        help_turn = self.bot.process_input("help")
        self.assertIn("What are your hours of operation?", help_turn.reply)

        for cmd in ("bye", "exit", "quit"):
            bot = RuleBasedChatbot(DEFAULT_DATASET)
            result = bot.process_input(cmd)
            self.assertTrue(result.should_exit, msg=f"Command '{cmd}' should exit")
            self.assertEqual(result.state, ConversationState.EXIT)


class CliRunnerTests(unittest.TestCase):
    def test_run_cli_handles_eof_cleanly(self) -> None:
        outputs: list[str] = []

        def fake_input(_prompt: str) -> str:
            raise EOFError

        code = run_cli(
            DEFAULT_DATASET_PATH,
            input_fn=fake_input,
            output_fn=outputs.append,
        )
        self.assertEqual(code, 0)
        self.assertTrue(any("Session interrupted" in line for line in outputs))

    def test_run_cli_strict_missing_file_returns_nonzero(self) -> None:
        outputs: list[str] = []
        code = run_cli(
            "missing_file.json",
            strict=True,
            input_fn=lambda _: "bye",
            output_fn=outputs.append,
        )
        self.assertEqual(code, 1)
        self.assertTrue(any(line.startswith("Error:") for line in outputs))

    def test_run_cli_interactive_sequence(self) -> None:
        scripted_inputs = iter(["hi", "what are your hours?", "exit"])
        outputs: list[str] = []
        code = run_cli(
            DEFAULT_DATASET_PATH,
            input_fn=lambda _: next(scripted_inputs),
            output_fn=outputs.append,
            show_state=True,
        )
        self.assertEqual(code, 0)
        joined = "\n".join(outputs)
        self.assertIn("9:00 AM to 6:00 PM IST", joined)
        self.assertIn("[exit] Assistant:", joined)


if __name__ == "__main__":
    unittest.main()
