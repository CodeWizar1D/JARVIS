"""Shared Ollama chat engine used by JARVIS terminal and desktop chat."""

from __future__ import annotations

import threading

import ollama

MODEL = "qwen3:8b"
MAX_HISTORY_TURNS = 6

_SYSTEM_PROMPT = (
    "You are JARVIS, a helpful, warm, natural-sounding AI assistant. "
    "Answer clearly and directly. Use concise explanations by default, but provide "
    "more detail when the user asks. Use formatting when it improves readability. "
    "Never claim to have performed a computer action unless the calling application "
    "has confirmed it."
)

_history: list[dict[str, str]] = []
_history_lock = threading.Lock()


def ask_model(question: str) -> str:
    """Send a user message to Ollama and retain a limited conversation history."""
    question = str(question).strip()
    if not question:
        return "Please enter a message."

    with _history_lock:
        messages = [
            {"role": "system", "content": _SYSTEM_PROMPT},
            *_history,
            {"role": "user", "content": question},
        ]
        try:
            response = ollama.chat(model=MODEL, messages=messages)
            answer = response["message"]["content"].strip()
            if not answer:
                answer = "I didn't get a response from the model."
            _history.extend([
                {"role": "user", "content": question},
                {"role": "assistant", "content": answer},
            ])
            del _history[:-MAX_HISTORY_TURNS * 2]
            return answer
        except Exception as exc:
            return (
                f"I couldn't connect to Ollama using {MODEL}. Make sure Ollama is "
                f"running and that the model is installed. Details: {exc}"
            )


def reset_history() -> None:
    """Clear the conversation history for this running JARVIS process."""
    with _history_lock:
        _history.clear()
