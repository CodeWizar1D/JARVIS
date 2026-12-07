"""Dark desktop chat window for the local JARVIS Ollama assistant."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import scrolledtext, ttk

from modules.ai_engine import MODEL, ask_model, reset_history


class JarvisChatWindow:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("JARVIS — Desktop Chat")
        self.root.geometry("920x680")
        self.root.minsize(640, 480)
        self.root.configure(bg="#10141d")

        self.bg = "#10141d"
        self.panel = "#191f2b"
        self.text = "#edf2f7"
        self.muted = "#9aa8ba"
        self.accent = "#55c7a5"

        self._build_ui()
        self._append("JARVIS", f"Online. Connected to the {MODEL} chat engine when Ollama is running.")
        self.entry.focus_set()

    def _build_ui(self) -> None:
        header = tk.Frame(self.root, bg=self.panel, padx=22, pady=16)
        header.pack(fill="x")

        title = tk.Label(
            header, text="JARVIS", bg=self.panel, fg=self.text,
            font=("Segoe UI Semibold", 18),
        )
        title.pack(side="left")

        self.status = tk.Label(
            header, text=f"LOCAL MODEL  •  {MODEL}", bg=self.panel, fg=self.accent,
            font=("Segoe UI", 9),
        )
        self.status.pack(side="left", padx=18, pady=(5, 0))

        clear_button = tk.Button(
            header, text="New chat", command=self.new_chat,
            bg="#2a3444", fg=self.text, activebackground="#39475b",
            activeforeground=self.text, relief="flat", padx=13, pady=7,
            cursor="hand2",
        )
        clear_button.pack(side="right")

        self.transcript = scrolledtext.ScrolledText(
            self.root, wrap="word", state="disabled",
            bg=self.bg, fg=self.text, insertbackground=self.text,
            relief="flat", padx=22, pady=20,
            font=("Segoe UI", 11), spacing1=4, spacing3=9,
        )
        self.transcript.pack(fill="both", expand=True, padx=0, pady=0)
        self.transcript.tag_configure("speaker", foreground=self.accent, font=("Segoe UI Semibold", 10))
        self.transcript.tag_configure("body", foreground=self.text, font=("Segoe UI", 11))
        self.transcript.tag_configure("user", foreground="#8db8ff", font=("Segoe UI Semibold", 10))
        self.transcript.tag_configure("muted", foreground=self.muted, font=("Segoe UI", 9))

        footer = tk.Frame(self.root, bg=self.panel, padx=18, pady=15)
        footer.pack(fill="x")

        self.entry = tk.Entry(
            footer, bg="#252e3d", fg=self.text, insertbackground=self.text,
            relief="flat", font=("Segoe UI", 11), borderwidth=0,
        )
        self.entry.pack(side="left", fill="x", expand=True, ipady=12, padx=(0, 10))
        self.entry.bind("<Return>", self._on_enter)

        self.send_button = tk.Button(
            footer, text="Send  ➤", command=self.send_message,
            bg=self.accent, fg="#071510", activebackground="#75d9ba",
            activeforeground="#071510", relief="flat", padx=20, pady=10,
            font=("Segoe UI Semibold", 10), cursor="hand2",
        )
        self.send_button.pack(side="right")

        self.hint = tk.Label(
            self.root, text="Enter to send  •  New chat clears this window's model history",
            bg=self.panel, fg=self.muted, font=("Segoe UI", 8), pady=5,
        )
        self.hint.pack(fill="x")

    def _append(self, speaker: str, message: str, is_user: bool = False) -> None:
        self.transcript.configure(state="normal")
        self.transcript.insert("end", f"{speaker}\n", "user" if is_user else "speaker")
        self.transcript.insert("end", f"{message}\n\n", "body")
        self.transcript.configure(state="disabled")
        self.transcript.see("end")

    def _on_enter(self, _event: tk.Event) -> str:
        self.send_message()
        return "break"

    def send_message(self) -> None:
        question = self.entry.get().strip()
        if not question:
            return

        self.entry.delete(0, "end")
        self._append("YOU", question, is_user=True)
        self.send_button.configure(state="disabled", text="Thinking…")
        self.status.configure(text="GENERATING RESPONSE", fg="#e6c879")

        worker = threading.Thread(target=self._get_response, args=(question,), daemon=True)
        worker.start()

    def _get_response(self, question: str) -> None:
        answer = ask_model(question)
        self.root.after(0, lambda: self._finish_response(answer))

    def _finish_response(self, answer: str) -> None:
        self._append("JARVIS", answer)
        self.send_button.configure(state="normal", text="Send  ➤")
        self.status.configure(text=f"LOCAL MODEL  •  {MODEL}", fg=self.accent)
        self.entry.focus_set()

    def new_chat(self) -> None:
        reset_history()
        self.transcript.configure(state="normal")
        self.transcript.delete("1.0", "end")
        self.transcript.configure(state="disabled")
        self._append("JARVIS", "New conversation started. What would you like to talk about?")
        self.entry.focus_set()


def main() -> None:
    root = tk.Tk()
    JarvisChatWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()
