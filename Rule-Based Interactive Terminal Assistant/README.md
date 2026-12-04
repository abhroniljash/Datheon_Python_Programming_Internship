# Rule-Based Interactive Terminal Assistant

A responsive, zero-dependency Python 3 terminal chatbot with **multi-intent recognition**, **regex + JSON FAQ matching**, **conversational state management**, and **graceful error/fallback handling**.

## Features

- **JSON Dataset Driven (`faq_dataset.json`)**: Loads greetings and FAQs from JSON with schema validation and automatic fallback to built-in defaults if the file is missing or malformed.
- **Input Normalization & Regex Parsing**: Lowercases, trims, collapses whitespace, splits compound queries into clauses, and extracts meaningful keywords using regular expressions (`re`).
- **Multi-Intent Recognition**: Handles compound user utterances in a single turn (e.g., `"Hi! What are your business hours and when will I receive my certificate?"` or `"Thanks, bye!"`).
- **Conversational State Management**: Tracks session lifecycle across `greeting -> intent_identification -> resolution -> exit`.
- **Graceful Fallbacks & Clean Exits**: Provides helpful guidance and near-miss FAQ suggestions for low-confidence queries, and exits cleanly on `'bye'`, `'exit'`, `'quit'`, `EOF`, or `Ctrl+C`.

## Project Structure

```text
.
├── chatbot.py            # Main interactive terminal assistant & intent engine
├── faq_dataset.json      # Greetings and customer/internship FAQ dataset
├── tests/
│   └── test_chatbot.py   # Automated unit tests (unittest)
├── .gitignore
└── README.md
```

## Quick Start

Requires **Python 3.10+** (standard library only, no external packages required).

```bash
python chatbot.py
```

### Optional CLI Flags

- `--dataset <path>`: Use a custom FAQ JSON file (default: `faq_dataset.json`).
- `--strict`: Exit with an error code (`1`) instead of falling back if the dataset cannot be loaded.
- `--show-state`: Display the current conversation state (`[greeting]`, `[intent_identification]`, `[resolution]`, `[exit]`) next to prompts and responses.

Example:

```bash
python chatbot.py --show-state
```

## Example Session

```text
Hello! I'm your Rule-Based Interactive Terminal Assistant.
Ask me about business hours, internship submissions, certificates, products, or support.
You can combine multiple questions in one message, type 'help' for topics, or 'bye' / 'exit' / 'quit' to leave.

You: Hi! What are your hours and how do I submit my internship project?
Assistant: Hello! Happy to help.
[Business Hours] We operate Monday through Friday from 9:00 AM to 6:00 PM IST.
[Project Submission] You can submit your public GitHub repository link through your Student Workspace.
Is there anything else I can help you with?

You: When will I receive my certificate?
Assistant: Certificates are reviewed and issued within 3-5 business days after your code review.
Is there anything else I can help you with?

You: Thanks, bye!
Assistant: Goodbye! Thanks for chatting, and have a great day.
```

## Running Tests

```bash
python -m unittest discover -s tests -v
```
