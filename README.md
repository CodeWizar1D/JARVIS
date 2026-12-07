# JARVIS

A Windows AI assistant powered by the local Ollama model `qwen3:8b`. It includes terminal chat, a separate desktop chat window, and the existing voice assistant.

## Requirements

- Python 3.10 or newer for terminal and desktop chat
- Ollama installed and running
- The `qwen3:8b` model downloaded locally

Pull the model once:

```powershell
ollama pull qwen3:8b
```

## Set up the Python environment

From the project directory, use your installed Python version:

```powershell
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

The terminal and desktop chat only require the Ollama Python package. Tkinter is included with standard Windows Python installations.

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
.\\.venv\\Scripts\\Activate.ps1
python gui.py
```

The desktop chat supports Enter to send and the New chat button to clear its current conversation history.

## Start the existing voice assistant

Voice dependencies are separate. Python 3.13 is recommended for the PyAudio installation on Windows:

```powershell
pip install -r requirements-voice.txt
python Jarvis.py
```

If PyAudio fails to install with your current Python version, create a separate Python 3.13 virtual environment for voice mode and install `requirements-voice.txt` there.

## Notes

- Terminal chat and desktop chat can run at the same time in separate terminals.
- Both use the shared Ollama chat implementation in `modules/ai_engine.py`.
- Each running interface keeps its own in-memory conversation history; histories are not synchronized between separate processes.
- The existing voice assistant remains available through `Jarvis.py` and uses the shared AI engine.
- The `.venv` folder and environment secrets are excluded from Git using `.gitignore`.
