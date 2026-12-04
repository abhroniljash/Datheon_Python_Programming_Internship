"""Rule-Based Interactive Terminal Assistant / Chatbot.

Implements a responsive conversational customer-support and FAQ assistant with:
- JSON FAQ dataset loading and schema validation with safe fallback
- Text normalization and regex-based keyword extraction
- Multi-intent recognition (regex intent rules + dynamic JSON FAQ matching)
- Conversational state management (greeting -> intent_identification -> resolution -> exit)
- Graceful low-confidence fallbacks and clean exit/error handling
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from enum import Enum
import json
from pathlib import Path
import re
import sys
from typing import Any, Callable


DEFAULT_DATASET_PATH = Path(__file__).resolve().parent / "faq_dataset.json"
CONFIDENCE_THRESHOLD = 0.45
SUGGESTION_THRESHOLD = 0.22

DEFAULT_DATASET: dict[str, Any] = {
    "greetings": [
        "hello",
        "hi",
        "hey",
        "good morning",
        "good afternoon",
    ],
    "faqs": [
        {
            "question": "What are your hours of operation?",
            "answer": "We operate Monday through Friday from 9:00 AM to 6:00 PM IST.",
        },
        {
            "question": "How do I submit my internship project?",
            "answer": "You can submit your public GitHub repository link through your Student Workspace.",
        },
        {
            "question": "When will I receive my certificate?",
            "answer": "Certificates are reviewed and issued within 3-5 business days after your code review.",
        },
    ],
}

STOP_WORDS: frozenset[str] = frozenset(
    {
        "a",
        "about",
        "after",
        "all",
        "am",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "but",
        "by",
        "can",
        "could",
        "do",
        "does",
        "for",
        "from",
        "get",
        "got",
        "have",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "just",
        "know",
        "me",
        "my",
        "need",
        "of",
        "on",
        "or",
        "our",
        "please",
        "tell",
        "that",
        "the",
        "their",
        "there",
        "they",
        "this",
        "to",
        "us",
        "want",
        "we",
        "what",
        "when",
        "where",
        "which",
        "who",
        "will",
        "with",
        "would",
        "you",
        "your",
    }
)


class DatasetError(Exception):
    """Raised when the FAQ dataset cannot be loaded or fails schema validation."""


class ConversationState(str, Enum):
    """Lifecycle states for a terminal assistant session."""

    GREETING = "greeting"
    INTENT_IDENTIFICATION = "intent_identification"
    RESOLUTION = "resolution"
    EXIT = "exit"


@dataclass(frozen=True)
class IntentMatch:
    """Represents a single recognized intent within user input."""

    intent_id: str
    category: str
    confidence: float
    response: str
    label: str = ""
    faq_index: int | None = None


@dataclass(frozen=True)
class IntentRule:
    """Declarative regex-based intent rule."""

    intent_id: str
    label: str
    patterns: tuple[re.Pattern[str], ...]
    faq_match_terms: tuple[str, ...] = ()
    fallback_response: str = ""
    base_confidence: float = 0.85


@dataclass
class BotTurnResult:
    """Structured outcome for a single conversational turn."""

    reply: str
    state: ConversationState
    matched_intents: list[IntentMatch] = field(default_factory=list)
    should_exit: bool = False
    is_fallback: bool = False


def normalize_text(raw_text: str) -> str:
    """Normalize raw user input by lowercasing, trimming, and collapsing whitespace."""
    if not isinstance(raw_text, str):
        raise TypeError("User input must be a string.")
    cleaned = raw_text.replace("\u2019", "'").replace("\u2018", "'")
    cleaned = cleaned.strip().lower()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned


def extract_keywords(text: str) -> list[str]:
    """Extract normalized, non-stopword alphanumeric tokens using regular expressions."""
    normalized = normalize_text(text)
    tokens = re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)?", normalized)
    keywords: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        if len(token) <= 1 or token in STOP_WORDS:
            continue
        if token not in seen:
            seen.add(token)
            keywords.append(token)
    return keywords


def split_clauses(normalized_text: str) -> list[str]:
    """Split a compound utterance into candidate clauses for multi-intent matching."""
    raw_clauses = re.split(r"(?:[?!.;,]+|\band\b|\balso\b|\bplus\b)+", normalized_text)
    clauses = [clause.strip() for clause in raw_clauses if clause and clause.strip()]
    return clauses or ([normalized_text] if normalized_text else [])


def validate_dataset(data: Any) -> dict[str, Any]:
    """Validate the loaded FAQ JSON payload and normalize its structure."""
    if not isinstance(data, dict):
        raise DatasetError("FAQ dataset root must be a JSON object.")

    raw_greetings = data.get("greetings", [])
    if not isinstance(raw_greetings, list) or not all(
        isinstance(item, str) and item.strip() for item in raw_greetings
    ):
        raise DatasetError("'greetings' must be a list of non-empty strings.")

    raw_faqs = data.get("faqs")
    if not isinstance(raw_faqs, list) or not raw_faqs:
        raise DatasetError("'faqs' must be a non-empty list of question/answer objects.")

    validated_faqs: list[dict[str, str]] = []
    for index, entry in enumerate(raw_faqs):
        if not isinstance(entry, dict):
            raise DatasetError(f"FAQ entry at index {index} must be a JSON object.")
        question = entry.get("question")
        answer = entry.get("answer")
        if not isinstance(question, str) or not question.strip():
            raise DatasetError(f"FAQ entry at index {index} is missing a valid 'question'.")
        if not isinstance(answer, str) or not answer.strip():
            raise DatasetError(f"FAQ entry at index {index} is missing a valid 'answer'.")
        validated_faqs.append(
            {"question": question.strip(), "answer": answer.strip()}
        )

    return {
        "greetings": [item.strip().lower() for item in raw_greetings],
        "faqs": validated_faqs,
    }


def load_faq_dataset(
    path: Path | str = DEFAULT_DATASET_PATH,
    *,
    fallback_to_default: bool = True,
) -> tuple[dict[str, Any], str | None]:
    """Load and validate an FAQ JSON dataset, optionally falling back to defaults."""
    dataset_path = Path(path)
    try:
        with dataset_path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        return validate_dataset(payload), None
    except (OSError, json.JSONDecodeError, DatasetError) as exc:
        if not fallback_to_default:
            raise DatasetError(f"Failed to load dataset from '{dataset_path}': {exc}") from exc
        warning = (
            f"Warning: Could not load '{dataset_path}' ({exc}). "
            "Using built-in default FAQ dataset."
        )
        return validate_dataset(DEFAULT_DATASET), warning


def _compile_word_patterns(phrases: tuple[str, ...]) -> tuple[re.Pattern[str], ...]:
    """Compile case-insensitive word-boundary regexes from literal phrases."""
    return tuple(re.compile(rf"\b{re.escape(phrase)}\b", re.IGNORECASE) for phrase in phrases)


def _stem_token(token: str) -> str:
    """Apply lightweight suffix stripping so singular/plural variants align."""
    for suffix in ("ings", "ing", "tion", "ions", "ies", "es", "s", "ed"):
        if len(token) > len(suffix) + 2 and token.endswith(suffix):
            if suffix == "ies":
                return token[:-3] + "y"
            return token[: -len(suffix)]
    return token


def _token_similarity(query_tokens: set[str], target_tokens: set[str]) -> float:
    """Compute stemmed overlap score between user query tokens and an FAQ question."""
    if not query_tokens or not target_tokens:
        return 0.0
    stemmed_query = {_stem_token(tok) for tok in query_tokens}
    stemmed_target = {_stem_token(tok) for tok in target_tokens}
    overlap = stemmed_query & stemmed_target
    if not overlap:
        return 0.0
    recall = len(overlap) / len(stemmed_target)
    precision = len(overlap) / len(stemmed_query)
    return min(0.95, 0.72 * recall + 0.28 * precision)


class RuleBasedChatbot:
    """Stateful rule-based conversational assistant with multi-intent recognition."""

    def __init__(
        self,
        dataset: dict[str, Any],
        *,
        confidence_threshold: float = CONFIDENCE_THRESHOLD,
    ) -> None:
        self.dataset = validate_dataset(dataset)
        self.confidence_threshold = confidence_threshold
        self.state = ConversationState.GREETING
        self.turn_count = 0
        self.consecutive_fallbacks = 0

        self._greeting_patterns = _compile_word_patterns(
            tuple(
                dict.fromkeys(
                    [
                        *self.dataset["greetings"],
                        "good evening",
                        "howdy",
                        "greetings",
                    ]
                )
            )
        )
        self._exit_patterns = (
            re.compile(r"\b(bye|goodbye|exit|quit|farewell)\b", re.IGNORECASE),
            re.compile(r"\bsee (you|ya)( later| soon)?\b", re.IGNORECASE),
        )
        self._help_patterns = (
            re.compile(
                r"\b(help|menu|topics|commands|options|capabilities)\b", re.IGNORECASE
            ),
            re.compile(r"\bwhat can you (do|help with|answer)\b", re.IGNORECASE),
        )
        self._gratitude_patterns = (
            re.compile(
                r"\b(thanks|thank you|thx|appreciate|cheers|helpful)\b", re.IGNORECASE
            ),
        )
        self._closure_patterns = (
            re.compile(
                r"^(no|nope|nah|nothing|nothing else|all good|that'?s all|i'?m good|no thanks)\.?$",
                re.IGNORECASE,
            ),
        )

        self._domain_rules: tuple[IntentRule, ...] = (
            IntentRule(
                intent_id="business_hours",
                label="Business Hours",
                patterns=(
                    re.compile(
                        r"\b(hours?|operat(e|ing|ion)|open(ing)?|clos(e|ing)|timing|timings|schedule)\b",
                        re.IGNORECASE,
                    ),
                    re.compile(
                        r"\b(business|working|office)\s+hours?\b", re.IGNORECASE
                    ),
                    re.compile(r"\bwhen (are|do) you open\b", re.IGNORECASE),
                ),
                faq_match_terms=("hours", "operation"),
                fallback_response="We operate Monday through Friday from 9:00 AM to 6:00 PM IST.",
                base_confidence=0.9,
            ),
            IntentRule(
                intent_id="project_submission",
                label="Project Submission",
                patterns=(
                    re.compile(
                        r"\b(submit|submitting|submission|upload|turn in)\b",
                        re.IGNORECASE,
                    ),
                    re.compile(
                        r"\b(github|repo(sitory)?|student workspace|internship project)\b",
                        re.IGNORECASE,
                    ),
                ),
                faq_match_terms=("submit", "internship", "project"),
                fallback_response=(
                    "You can submit your public GitHub repository link through your Student Workspace."
                ),
                base_confidence=0.9,
            ),
            IntentRule(
                intent_id="certificate_info",
                label="Certificates",
                patterns=(
                    re.compile(
                        r"\b(certificate|certificates|certification|credential|diploma)\b",
                        re.IGNORECASE,
                    ),
                    re.compile(
                        r"\b(code review|issued?|receive.*certificate)\b",
                        re.IGNORECASE,
                    ),
                ),
                faq_match_terms=("receive", "certificate"),
                fallback_response=(
                    "Certificates are reviewed and issued within 3-5 business days after your code review."
                ),
                base_confidence=0.9,
            ),
            IntentRule(
                intent_id="product_overview",
                label="Products & Services",
                patterns=(
                    re.compile(
                        r"\b(products?|services?|offer(ings?)?|tracks?|programs?)\b",
                        re.IGNORECASE,
                    ),
                    re.compile(
                        r"\bwhat do you (sell|offer|provide|have)\b", re.IGNORECASE
                    ),
                ),
                faq_match_terms=("products", "services", "offer"),
                fallback_response=(
                    "We offer guided Python programming internships, project-based learning tracks, "
                    "automated code reviews, and developer support tools."
                ),
                base_confidence=0.86,
            ),
            IntentRule(
                intent_id="pricing_refund",
                label="Pricing & Refunds",
                patterns=(
                    re.compile(
                        r"\b(pric(e|ing)|cost|fees?|refunds?|money\s*back|paid|free)\b",
                        re.IGNORECASE,
                    ),
                ),
                faq_match_terms=("pricing", "refund", "policy"),
                fallback_response=(
                    "Core internship tracks include free workspace access, and paid product plans "
                    "are eligible for a full refund within 14 days of purchase."
                ),
                base_confidence=0.86,
            ),
            IntentRule(
                intent_id="customer_support",
                label="Customer Support",
                patterns=(
                    re.compile(
                        r"\b(contact|support|email|help\s*desk|customer\s*service|reach\s*out)\b",
                        re.IGNORECASE,
                    ),
                    re.compile(r"\btalk to (a )?(human|person|agent)\b", re.IGNORECASE),
                ),
                faq_match_terms=("contact", "customer", "support"),
                fallback_response=(
                    "You can reach customer support via your Student Workspace help desk or email "
                    "support during business hours (Monday to Friday, 9:00 AM to 6:00 PM IST)."
                ),
                base_confidence=0.86,
            ),
        )

        self._faq_keywords: list[set[str]] = [
            set(extract_keywords(faq["question"])) for faq in self.dataset["faqs"]
        ]

    def welcome_banner(self) -> str:
        """Return the initial greeting displayed when starting an interactive session."""
        return (
            "Hello! I'm your Rule-Based Interactive Terminal Assistant.\n"
            "Ask me about business hours, internship submissions, certificates, products, or support.\n"
            "You can combine multiple questions in one message, type 'help' for topics, "
            "or 'bye' / 'exit' / 'quit' to leave."
        )

    def _find_faq_for_rule(self, rule: IntentRule) -> tuple[int | None, str]:
        """Resolve a rule's response dynamically from the loaded JSON FAQ entries if present."""
        if rule.faq_match_terms:
            for idx, faq in enumerate(self.dataset["faqs"]):
                question_lower = faq["question"].lower()
                if all(term in question_lower for term in rule.faq_match_terms):
                    return idx, faq["answer"]
            for idx, faq in enumerate(self.dataset["faqs"]):
                question_lower = faq["question"].lower()
                if any(term in question_lower for term in rule.faq_match_terms):
                    return idx, faq["answer"]
        return None, rule.fallback_response

    def _format_topics_help(self) -> str:
        """Build a clean list of supported FAQ topics and terminal commands."""
        lines = ["Here is what I can help you with:"]
        for faq in self.dataset["faqs"]:
            lines.append(f"  - {faq['question']}")
        lines.append("Commands: 'help' (show topics), 'bye' / 'exit' / 'quit' (end session).")
        return "\n".join(lines)

    def _match_dynamic_faqs(
        self,
        clauses: list[str],
        already_matched_faq_indices: set[int],
    ) -> tuple[list[IntentMatch], tuple[int, float] | None]:
        """Score every FAQ entry dynamically across clauses for custom JSON datasets."""
        matches: list[IntentMatch] = []
        best_near_miss: tuple[int, float] | None = None

        for idx, faq in enumerate(self.dataset["faqs"]):
            if idx in already_matched_faq_indices:
                continue
            target_tokens = self._faq_keywords[idx]
            best_score = 0.0
            for clause in clauses:
                clause_tokens = set(extract_keywords(clause))
                score = _token_similarity(clause_tokens, target_tokens)
                if score > best_score:
                    best_score = score

            if best_score >= self.confidence_threshold:
                matches.append(
                    IntentMatch(
                        intent_id=f"faq_{idx}",
                        category="faq",
                        confidence=round(best_score, 2),
                        response=faq["answer"],
                        label=faq["question"],
                        faq_index=idx,
                    )
                )
            elif best_score >= SUGGESTION_THRESHOLD:
                if best_near_miss is None or best_score > best_near_miss[1]:
                    best_near_miss = (idx, best_score)

        return matches, best_near_miss

    def identify_intents(
        self, normalized_text: str
    ) -> tuple[list[IntentMatch], tuple[int, float] | None]:
        """Extract all recognized intents in a single user message."""
        matches: list[IntentMatch] = []
        clauses = split_clauses(normalized_text)
        matched_faq_indices: set[int] = set()

        if any(pattern.search(normalized_text) for pattern in self._greeting_patterns):
            matches.append(
                IntentMatch(
                    intent_id="greeting",
                    category="greeting",
                    confidence=0.95,
                    response="Hello! Nice to meet you.",
                    label="Greeting",
                )
            )

        for rule in self._domain_rules:
            hit_count = sum(
                1 for pattern in rule.patterns if pattern.search(normalized_text)
            )
            if hit_count == 0:
                continue
            confidence = min(0.99, rule.base_confidence + 0.04 * (hit_count - 1))
            faq_idx, answer = self._find_faq_for_rule(rule)
            if faq_idx is not None:
                matched_faq_indices.add(faq_idx)
            matches.append(
                IntentMatch(
                    intent_id=rule.intent_id,
                    category="faq",
                    confidence=round(confidence, 2),
                    response=answer,
                    label=rule.label,
                    faq_index=faq_idx,
                )
            )

        dynamic_matches, best_near_miss = self._match_dynamic_faqs(
            clauses, matched_faq_indices
        )
        matches.extend(dynamic_matches)

        if any(pattern.search(normalized_text) for pattern in self._help_patterns):
            matches.append(
                IntentMatch(
                    intent_id="help",
                    category="help",
                    confidence=0.95,
                    response=self._format_topics_help(),
                    label="Help",
                )
            )

        if any(pattern.search(normalized_text) for pattern in self._gratitude_patterns):
            matches.append(
                IntentMatch(
                    intent_id="gratitude",
                    category="gratitude",
                    confidence=0.9,
                    response="You're welcome! Happy to help.",
                    label="Gratitude",
                )
            )

        if any(pattern.search(normalized_text) for pattern in self._exit_patterns):
            matches.append(
                IntentMatch(
                    intent_id="exit",
                    category="exit",
                    confidence=0.99,
                    response="Goodbye! Thanks for chatting, and have a great day.",
                    label="Exit",
                )
            )

        return matches, best_near_miss

    def process_input(self, raw_input: str) -> BotTurnResult:
        """Process one user utterance, update conversation state, and return the response."""
        if self.state == ConversationState.EXIT:
            return BotTurnResult(
                reply="This session has ended. Please restart the assistant for a new session.",
                state=self.state,
                should_exit=True,
            )

        normalized = normalize_text(raw_input)
        if not normalized or not re.search(r"[a-z0-9]", normalized):
            return BotTurnResult(
                reply="Please enter a question or command (type 'help' for topics, or 'bye' to exit).",
                state=self.state,
            )

        self.turn_count += 1
        matches, near_miss = self.identify_intents(normalized)

        has_exit = any(m.category == "exit" for m in matches)
        faq_or_help = [m for m in matches if m.category in ("faq", "help")]
        has_greeting = any(m.category == "greeting" for m in matches)
        has_gratitude = any(m.category == "gratitude" for m in matches)

        # Handle conversational closure right after resolving an inquiry.
        if (
            not matches
            and self.state == ConversationState.RESOLUTION
            and any(pattern.search(normalized) for pattern in self._closure_patterns)
        ):
            self.consecutive_fallbacks = 0
            return BotTurnResult(
                reply=(
                    "Glad I could help! Feel free to ask another question anytime, "
                    "or type 'bye', 'exit', or 'quit' to close the assistant."
                ),
                state=self.state,
            )

        # No intent met the confidence threshold -> graceful fallback.
        if not matches:
            self.consecutive_fallbacks += 1
            if self.state == ConversationState.GREETING:
                self.state = ConversationState.INTENT_IDENTIFICATION
            elif self.state == ConversationState.RESOLUTION:
                self.state = ConversationState.INTENT_IDENTIFICATION

            fallback_lines = [
                "I'm not fully sure I understood that request."
            ]
            if near_miss is not None:
                suggested_faq = self.dataset["faqs"][near_miss[0]]
                fallback_lines.append(
                    f"Did you mean: \"{suggested_faq['question']}\"?"
                )
            if self.consecutive_fallbacks >= 2:
                fallback_lines.append(self._format_topics_help())
            else:
                fallback_lines.append(
                    "Try asking about business hours, internship submission, certificates, "
                    "products, or type 'help' to see all topics."
                )

            return BotTurnResult(
                reply="\n".join(fallback_lines),
                state=self.state,
                is_fallback=True,
            )

        self.consecutive_fallbacks = 0
        response_parts: list[str] = []

        if has_greeting:
            if faq_or_help or has_exit:
                response_parts.append("Hello! Happy to help.")
            else:
                self.state = ConversationState.INTENT_IDENTIFICATION
                response_parts.append(
                    "Hello! How can I assist you today?\n"
                    "You can ask about business hours, submitting your internship project, "
                    "certificates, products, or type 'help' for all topics."
                )

        if faq_or_help:
            if len(faq_or_help) == 1:
                response_parts.append(faq_or_help[0].response)
            else:
                for item in faq_or_help:
                    if item.category == "help":
                        response_parts.append(item.response)
                    else:
                        response_parts.append(f"[{item.label}] {item.response}")

        if has_gratitude and not has_exit:
            response_parts.append("You're welcome! Let me know if you need anything else.")

        if has_exit:
            self.state = ConversationState.EXIT
            exit_msg = next(m.response for m in matches if m.category == "exit")
            response_parts.append(exit_msg)
            return BotTurnResult(
                reply="\n".join(response_parts),
                state=self.state,
                matched_intents=matches,
                should_exit=True,
            )

        if faq_or_help:
            self.state = ConversationState.RESOLUTION
            if not has_gratitude and all(m.category == "faq" for m in faq_or_help):
                response_parts.append("Is there anything else I can help you with?")
        elif has_gratitude:
            if self.state == ConversationState.GREETING:
                self.state = ConversationState.INTENT_IDENTIFICATION

        return BotTurnResult(
            reply="\n".join(response_parts),
            state=self.state,
            matched_intents=matches,
        )


def run_cli(
    dataset_path: Path | str = DEFAULT_DATASET_PATH,
    *,
    strict: bool = False,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
    show_state: bool = False,
) -> int:
    """Run the interactive terminal loop with clean signal and EOF error handling."""
    try:
        dataset, warning = load_faq_dataset(
            dataset_path, fallback_to_default=not strict
        )
    except DatasetError as exc:
        output_fn(f"Error: {exc}")
        return 1

    if warning:
        output_fn(warning)

    bot = RuleBasedChatbot(dataset)
    output_fn(bot.welcome_banner())

    while bot.state != ConversationState.EXIT:
        prompt = f"\n[{bot.state.value}] You: " if show_state else "\nYou: "
        try:
            user_text = input_fn(prompt)
        except (KeyboardInterrupt, EOFError):
            output_fn("\nAssistant: Session interrupted. Goodbye!")
            bot.state = ConversationState.EXIT
            return 0

        result = bot.process_input(user_text)
        prefix = f"[{result.state.value}] Assistant:" if show_state else "Assistant:"
        output_fn(f"{prefix} {result.reply}")
        if result.should_exit:
            break

    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for the terminal assistant."""
    parser = argparse.ArgumentParser(
        description="Rule-Based Interactive Terminal Assistant / Chatbot"
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=DEFAULT_DATASET_PATH,
        help="Path to the FAQ JSON dataset (default: faq_dataset.json).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with an error instead of falling back if the dataset is missing or invalid.",
    )
    parser.add_argument(
        "--show-state",
        action="store_true",
        help="Display the current conversation state next to prompts and responses.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    args = parse_args(argv)
    return run_cli(
        dataset_path=args.dataset,
        strict=args.strict,
        show_state=args.show_state,
    )


if __name__ == "__main__":
    sys.exit(main())
