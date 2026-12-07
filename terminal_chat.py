"""Text-only terminal chat for the local JARVIS Ollama model."""

from modules.ai_engine import MODEL, ask_model, reset_history


def main() -> None:
    print("=" * 58)
    print("JARVIS TERMINAL CHAT")
    print(f"Model: {MODEL}")
    print("Commands: /new clears the conversation, /exit closes chat")
    print("=" * 58)
    print("JARVIS: Online. Ask me anything.\n")

    while True:
        try:
            message = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nJARVIS: Goodbye.")
            break

        if not message:
            continue

        command = message.casefold()
        if command in {"/exit", "/quit", "exit", "quit"}:
            print("JARVIS: Goodbye.")
            break

        if command in {"/new", "/clear"}:
            reset_history()
            print("JARVIS: Conversation history cleared.\n")
            continue

        print("\nJARVIS is thinking...\n")
        answer = ask_model(message)
        print(f"JARVIS: {answer}\n")


if __name__ == "__main__":
    main()
