# JARVIS

A Windows AI assistant powered by the local Ollama model `qwen3:8b`.

## Requirements

- Python 3.13 recommended for the voice assistant dependencies
- Ollama installed and running
- The `qwen3:8b` model downloaded locally

Pull the model once:

```powershell
ollama pull qwen3:8b
```

## Set up the Python environment

From the project directory:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

The terminal and desktop chat only need the core dependency in `requirements.txt`.

## Start terminal chat

```powershell
python terminal_chat.py
```

Commands inside terminal chat:

- `/new` — clear the current conversation history
- `/exit` — close terminal chat

## Start the desktop chat window

Open a second VS Code terminal in the project directory, activate the same environment, then run:

```powershell
python gui.py
```

The desktop chat supports Enter to send and the New chat button to clear its current conversation history. Tkinter is included with standard Windows Python installations.

## Start the existing voice assistant

Install the optional voice dependencies:

```powershell
pip install -r requirements-voice.txt
```

Then start the existing wake-word voice assistant:

```powershell
python Jarvis.py
```

## Notes

- Terminal chat and desktop chat can run at the same time in separate terminals.
- Both use the same shared Ollama chat implementation in `modules/ai_engine.py`.
- Each running interface keeps its own in-memory conversation history; histories are not synchronized between separate processes.
- The existing voice assistant remains available through `Jarvis.py`.
- The `.venv` folder and environment secrets are excluded from Git using `.gitignore`.
