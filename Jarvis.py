"""Voice-first Windows assistant using an existing Ollama text model.

Screen questions use OCR to extract visible text. qwen3:8b is text-only, so this
does not interpret visual details such as icons, charts, or images.
"""

from __future__ import annotations

import datetime as dt
import base64
import difflib
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import ollama
import pyttsx3
import speech_recognition as sr 


# ---------------------------- Settings ----------------------------
MODEL = "qwen3:8b"
WAKE_WORD = "jarvis"
REQUIRE_WAKE_WORD = True
MAX_HISTORY_TURNS = 6

# Edit paths here if an app is installed somewhere nonstandard.
APPS = {
    "notepad": {"launch": ["notepad.exe"], "process": "notepad.exe"},
    "calculator": {"launch": ["calc.exe"], "process": "CalculatorApp.exe"},
    "chrome": {"launch": ["cmd", "/c", "start", "", "chrome"], "process": "chrome.exe"},
    "edge": {"launch": ["cmd", "/c", "start", "", "msedge"], "process": "msedge.exe"},
    "opera gx": {"launch": ["cmd", "/c", "start", "", "opera"], "process": "opera.exe"},
    "vs code": {"launch": ["cmd", "/c", "start", "", "code"], "process": "Code.exe"},
    "steam": {"launch": ["cmd", "/c", "start", "", "steam"], "process": "steam.exe"},
}
_START_APPS_CACHE: list[dict[str, str]] | None = None


# ------------------------- Voice input/output ----------------------
recognizer = sr.Recognizer()
recognizer.dynamic_energy_threshold = True
recognizer.pause_threshold = 1.35
recognizer.non_speaking_duration = 0.5

voice = pyttsx3.init()
voice.setProperty("rate", 160)
voice.setProperty("volume", 1.0)
# Prefer a familiar built-in Windows voice when one is installed; otherwise
# pyttsx3 keeps the system's current default voice.
preferred_voice_names = ("zira", "aria", "jenny", "david", "mark")
for candidate in voice.getProperty("voices"):
    if any(name in candidate.name.lower() for name in preferred_voice_names):
        voice.setProperty("voice", candidate.id)
        break

speech_lock = threading.Lock()


def speak(message: str) -> None:
    message = re.sub(r"\s+", " ", str(message)).strip()
    if not message:
        return
    print(f"\nJARVIS: {message}\n")
    with speech_lock:
        # Use Windows SAPI directly for each reply. This avoids pyttsx3's
        # occasionally silent/reused event loop after repeated utterances.
        if sys.platform == "win32":
            encoded_message = base64.b64encode(message.encode("utf-8")).decode("ascii")
            powershell_script = (
                "Add-Type -AssemblyName System.Speech; "
                "$b=[Console]::In.ReadToEnd(); "
                "$t=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($b)); "
                "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                "$s.Volume=100; $s.Rate=0; $s.Speak($t); $s.Dispose()"
            )
            try:
                result = subprocess.run(
                    ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", powershell_script],
                    input=encoded_message,
                    text=True,
                    capture_output=True,
                    timeout=max(30, len(message) // 8),
                    check=False,
                )
                if result.returncode == 0:
                    return
                print(f"Windows speech error: {result.stderr.strip()}")
            except Exception as exc:
                print(f"Windows speech unavailable; trying pyttsx3: {exc}")

        # Fallback for systems where Windows SAPI is unavailable.
        try:
            voice.stop()
            voice.say(message)
            voice.runAndWait()
        except Exception as exc:
            print(f"Voice output error: {exc}")


def listen(timeout: int | None = None, phrase_time_limit: int = 12) -> str | None:
    try:
        with sr.Microphone() as source:
            print("Listening..." if timeout is None else "Waiting for wake word...")
            audio = recognizer.listen(
                source, timeout=timeout, phrase_time_limit=phrase_time_limit
            )
        text = recognizer.recognize_google(audio).strip()
        print(f"You: {text}")
        return text
    except sr.WaitTimeoutError:
        return None
    except sr.UnknownValueError:
        return None
    except sr.RequestError as exc:
        print(f"Speech recognition service error: {exc}")
        speak("Speech recognition is unavailable right now. Check your internet connection.")
        time.sleep(2)
        return None
    except OSError as exc:
        print(f"Microphone error: {exc}")
        speak("I cannot access the microphone. Check your Windows microphone settings.")
        raise


# ------------------------------ Screen -----------------------------
def read_screen_text() -> str:
    """OCR the current desktop. Requires pytesseract and the Tesseract app."""
    try:
        import pyautogui
        import pytesseract
    except ImportError as exc:
        raise RuntimeError(
            "Screen reading needs the optional packages. Run: "
            "python -m pip install pyautogui pytesseract pillow"
        ) from exc

    # Optional override, for example: TESSERACT_EXE=C:\\Program Files\\Tesseract-OCR\\tesseract.exe
    executable = os.environ.get("TESSERACT_EXE")
    default_executable = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    if not executable and default_executable.exists():
        executable = str(default_executable)
    if executable:
        pytesseract.pytesseract.tesseract_cmd = executable
    image = pyautogui.screenshot()
    text = pytesseract.image_to_string(image).strip()
    return text[:10000]


def ask_about_screen(question: str) -> str:
    try:
        extracted = read_screen_text()
    except Exception as exc:
        return f"I couldn't read the screen. {exc}"
    if not extracted:
        return "I couldn't detect readable text on the screen. I can read text, but not identify images or icons with this model."
    prompt = (
        "You have OCR text captured from the user's current screen below. Answer the question "
        "directly from that text. Do not say that you cannot see the screen; instead explain "
        "what the captured text shows. If the OCR is incomplete, say which details were not "
        "captured. Do not infer pictures, icons, or layout from text alone.\n\n"
        f"OCR TEXT:\n{extracted}\n\nUSER QUESTION: {question}"
    )
    return ask_model(prompt)


# ----------------------- Active app interaction --------------------
def click_visible_text(label: str, double: bool = False) -> str:
    """Find visible OCR text on the desktop and click its center."""
    try:
        import pyautogui
        import pytesseract
        from pytesseract import Output
    except ImportError:
        return "Screen controls need pyautogui and pytesseract. Install them with: py -3.13 -m pip install pyautogui pytesseract pillow"

    try:
        configured = os.environ.get("TESSERACT_EXE")
        default_exe = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
        if configured:
            pytesseract.pytesseract.tesseract_cmd = configured
        elif default_exe.exists():
            pytesseract.pytesseract.tesseract_cmd = str(default_exe)

        screen = pyautogui.screenshot()
        data = pytesseract.image_to_data(screen, output_type=Output.DICT)
        lines: dict[tuple[int, int, int], list[dict[str, int | str]]] = {}
        for i, raw_word in enumerate(data["text"]):
            word = raw_word.strip()
            if not word:
                continue
            key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            lines.setdefault(key, []).append({
                "text": word,
                "x": int(data["left"][i]),
                "y": int(data["top"][i]),
                "w": int(data["width"][i]),
                "h": int(data["height"][i]),
            })

        wanted = normalize_app_name(label)
        candidates: list[tuple[float, list[dict[str, int | str]]]] = []
        wanted_words = max(1, len(label.split()))
        for words in lines.values():
            for size in range(max(1, wanted_words - 1), wanted_words + 2):
                for start in range(0, len(words) - size + 1):
                    span = words[start:start + size]
                    seen = normalize_app_name(" ".join(str(item["text"]) for item in span))
                    if not seen:
                        continue
                    score = difflib.SequenceMatcher(None, wanted, seen).ratio()
                    if seen == wanted:
                        score = 1.0
                    if score >= 0.86:
                        candidates.append((score, span))

        if not candidates:
            return f"I couldn't find a visible button or label matching {label}. Keep the target app in front and try its exact button text."
        candidates.sort(key=lambda item: item[0], reverse=True)
        if len(candidates) > 1 and candidates[0][0] < 1.0 and candidates[0][0] - candidates[1][0] < 0.04:
            return f"I found more than one possible match for {label}. Say the exact button text."

        span = candidates[0][1]
        left = min(int(item["x"]) for item in span)
        top = min(int(item["y"]) for item in span)
        right = max(int(item["x"]) + int(item["w"]) for item in span)
        bottom = max(int(item["y"]) + int(item["h"]) for item in span)
        # OCR coordinates come from the captured bitmap. Convert them to the
        # coordinate space PyAutoGUI uses, which can differ with Windows DPI scaling.
        screen_width, screen_height = screen.size
        desktop_width, desktop_height = pyautogui.size()
        x = round(((left + right) / 2) * desktop_width / screen_width)
        y = round(((top + bottom) / 2) * desktop_height / screen_height)
        x = max(0, min(x, desktop_width - 1))
        y = max(0, min(y, desktop_height - 1))
        if double:
            pyautogui.doubleClick(x, y, interval=0.15)
        else:
            pyautogui.moveTo(x, y, duration=0.15)
            pyautogui.click(x, y)
        time.sleep(0.5)
        return f"Clicked {label}."
    except Exception as exc:
        return f"I couldn't interact with the screen: {exc}"


def plan_and_perform_ui_action(command: str) -> str:
    """Ask Qwen to map a natural-language task to one visible UI action."""
    try:
        screen_text = read_screen_text()
    except Exception as exc:
        return f"I couldn't inspect the active app. {exc}"
    if not screen_text:
        return "I couldn't read text in the active app. Make sure its window is visible and try again."

    system = (
        "You map one user's desktop instruction to exactly one action using only the OCR text "
        "from the active window. Return one JSON object, no markdown, with keys action, target, "
        "message. action must be click_text, double_click_text, press_key, type_text, scroll_up, "
        "scroll_down, or none. For click actions, target must be an exact visible label copied "
        "from OCR; choose the label that best accomplishes the user's request, using surrounding "
        "screen text for context. Never invent a label or assume a click succeeded. Use press_key "
        "only for a clearly requested key action. Use type_text only for text the user explicitly "
        "asked to enter. If no safe, clearly matching action exists, use none and explain briefly."
    )
    user = f"USER REQUEST: {command}\n\nOCR FROM ACTIVE APP:\n{screen_text[:8000]}"
    try:
        response = ollama.chat(
            model=MODEL,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            options={"temperature": 0},
        )
        raw = response["message"]["content"].strip()
        json_match = re.search(r"\{.*\}", raw, flags=re.S)
        if not json_match:
            return "I couldn't safely determine which visible control matches that request. Try naming its button."
        plan = json.loads(json_match.group(0))
    except Exception as exc:
        return f"I couldn't plan that screen action with {MODEL}. {exc}"

    action = str(plan.get("action", "none")).lower()
    target = str(plan.get("target", "")).strip()
    message = str(plan.get("message", "")).strip()
    if action in {"click_text", "double_click_text"}:
        if not target or normalize_app_name(target) not in normalize_app_name(screen_text):
            return "Qwen selected text that isn't present in the screen reading, so I did not click. Try naming the visible button."
        return click_visible_text(target, double=(action == "double_click_text"))

    try:
        import pyautogui
    except ImportError:
        return "Desktop controls need pyautogui. Install it with: py -3.13 -m pip install pyautogui"
    if action == "press_key":
        allowed = {"enter", "return", "escape", "esc", "tab", "space", "backspace", "delete", "up", "down", "left", "right", "f5", "f11"}
        key = target.lower()
        if key not in allowed:
            return "I won't press an unrecognized key. Say a specific key such as Enter, Escape, or F11."
        pyautogui.press({"return": "enter", "esc": "esc"}.get(key, key))
        return message or f"Pressed {key}."
    if action == "type_text":
        if not target:
            return "I don't have text to type. Say the text you want entered."
        pyautogui.write(target, interval=0.03)
        return "Typed the requested text."
    if action == "scroll_up":
        pyautogui.scroll(5)
        return "Scrolled up."
    if action == "scroll_down":
        pyautogui.scroll(-5)
        return "Scrolled down."
    return message or "I couldn't find a clear, safe action for that request. Try naming the button or action."


def handle_desktop_action(command: str) -> str | None:
    """Handle simple, spoken UI actions in whichever app is currently active."""
    text = command.lower().strip()
    try:
        import pyautogui
    except ImportError:
        pyautogui = None

    double_match = re.search(r"\bdouble[- ]click\s+(?:on\s+)?(?:the\s+)?(.+?)\s*$", text)
    click_match = re.search(r"\b(?:click|select|tap)\s+(?:on\s+)?(?:the\s+)?(.+?)\s*$", text)
    if double_match:
        return click_visible_text(double_match.group(1).strip(" .!?"), double=True)
    if click_match:
        return click_visible_text(click_match.group(1).strip(" .!?"))

    key_match = re.search(r"\b(?:press|hit)\s+(enter|return|escape|esc|tab|space|backspace|delete|up|down|left|right)\b", text)
    if key_match:
        if pyautogui is None:
            return "Keyboard controls need pyautogui. Install it with: py -3.13 -m pip install pyautogui"
        keys = {"return": "enter", "esc": "esc", "space": "space"}
        pyautogui.press(keys.get(key_match.group(1), key_match.group(1)))
        return f"Pressed {key_match.group(1)}."

    scroll_match = re.search(r"\bscroll\s+(up|down)\b", text)
    if scroll_match:
        if pyautogui is None:
            return "Scrolling needs pyautogui. Install it with: py -3.13 -m pip install pyautogui"
        pyautogui.scroll(5 if scroll_match.group(1) == "up" else -5)
        return f"Scrolled {scroll_match.group(1)}."

    type_match = re.search(r"\b(?:type|write)\s+(.+)$", command, flags=re.I)
    if type_match:
        if pyautogui is None:
            return "Typing needs pyautogui. Install it with: py -3.13 -m pip install pyautogui"
        pyautogui.write(type_match.group(1), interval=0.03)
        return "Typed that."

    # Let the model resolve higher-level, app-independent tasks (for example,
    # entering a game) to the exact control visible in the current window.
    if re.search(r"\b(?:enter|start|launch|play|join|choose|pick|select|navigate|go to|get into|maximize|minimize|fullscreen|full screen)\b", text):
        return plan_and_perform_ui_action(command)
    return None


# --------------------------- PC actions ----------------------------
def find_app(name: str) -> str | None:
    normalized = name.lower().strip()
    aliases = {"visual studio code": "vs code", "vscode": "vs code", "opera": "opera gx"}
    normalized = aliases.get(normalized, normalized)
    return normalized if normalized in APPS else None


def get_windows_start_apps() -> list[dict[str, str]]:
    """Read installed launchable app names from Windows Start menu indexing."""
    global _START_APPS_CACHE
    if _START_APPS_CACHE is not None:
        return _START_APPS_CACHE
    try:
        query = (
            "Get-StartApps | Select-Object Name,AppID | "
            "ConvertTo-Json -Compress"
        )
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", query],
            capture_output=True,
            text=True,
            timeout=12,
            check=False,
        )
        if result.returncode == 0 and result.stdout.strip():
            parsed = json.loads(result.stdout)
            entries = parsed if isinstance(parsed, list) else [parsed]
            _START_APPS_CACHE = [
                {"name": str(item.get("Name", "")).strip(), "app_id": str(item.get("AppID", "")).strip()}
                for item in entries
                if item.get("Name") and item.get("AppID")
            ]
        else:
            _START_APPS_CACHE = []
    except Exception as exc:
        print(f"Could not search the Windows app list: {exc}")
        _START_APPS_CACHE = []
    return _START_APPS_CACHE


def normalize_app_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", name.casefold())


def launch_app(name: str) -> str:
    app_name = find_app(name)
    if app_name:
        try:
            subprocess.Popen(APPS[app_name]["launch"], shell=False)
            return f"Opening {app_name}."
        except OSError as exc:
            return f"I couldn't open {app_name}. Check that it is installed. {exc}"

    installed = get_windows_start_apps()
    requested = normalize_app_name(name)
    exact = [item for item in installed if normalize_app_name(item["name"]) == requested]
    if len(exact) == 1:
        selected = exact[0]
    else:
        partial = [
            item for item in installed
            if requested and requested in normalize_app_name(item["name"])
        ]
        if len(partial) == 1:
            selected = partial[0]
        else:
            names = list(dict.fromkeys(item["name"] for item in installed))
            normalized_names = {normalize_app_name(display): display for display in names}
            close_keys = difflib.get_close_matches(
                requested, list(normalized_names), n=2, cutoff=0.82
            )
            close = [normalized_names[key] for key in close_keys]
            if len(close) == 1:
                selected = next(item for item in installed if item["name"] == close[0])
            elif len(close) > 1:
                return f"I found several apps with similar names: {', '.join(close)}. Say the app's exact name."
            else:
                return f"I couldn't find {name} in your Windows Start menu. Search it there once to confirm it is installed, then try its displayed name."

    try:
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{selected['app_id']}"])
        return f"Opening {selected['name']}."
    except OSError as exc:
        return f"I found {selected['name']}, but Windows couldn't launch it. {exc}"


def close_app(name: str) -> str:
    app_name = find_app(name)
    if not app_name:
        return f"I can close only configured apps: {', '.join(APPS)}."
    process = APPS[app_name]["process"]
    # This is limited to the named app allowlist; arbitrary shell commands are never run.
    result = subprocess.run(
        ["taskkill", "/IM", process, "/T", "/F"],
        capture_output=True,
        text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode == 0:
        return f"Closed {app_name}."
    if "not found" in (result.stdout + result.stderr).lower():
        return f"{app_name} does not appear to be running."
    return f"I couldn't close {app_name}. {result.stderr.strip()}"


def handle_local_command(command: str) -> str | None:
    text = command.lower().strip()
    if text in {"exit", "quit", "goodbye", "shutdown jarvis", "stop listening"}:
        return "__EXIT__"
    screen_question = (
        "screen" in text
        and any(word in text for word in ("what", "read", "explain", "show", "describe", "listen", "look"))
    ) or any(phrase in text for phrase in ("screen says", "what's displayed", "what is displayed"))
    if screen_question:
        return ask_about_screen(command)
    desktop_action = handle_desktop_action(command)
    if desktop_action is not None:
        return desktop_action
    match = re.search(r"\b(?:open|launch|start|run)\s+(?:(?:the|app|application)\s+)*(.*?)\s*$", text)
    if match:
        return launch_app(match.group(1).strip(" .!?"))
    match = re.search(r"\b(?:close|quit|exit)\s+(?:the\s+)?(.+?)\s*$", text)
    if match:
        return close_app(match.group(1).strip(" .!?"))
    if "time" in text and any(word in text for word in ("what", "tell", "current")):
        return f"It is {dt.datetime.now().strftime('%I:%M %p')} on {dt.datetime.now().strftime('%A, %B %d')} ."
    return None


# -------------------------- Ollama model ---------------------------
history: list[dict[str, str]] = []


def ask_model(question: str) -> str:
    messages = [
        {
            "role": "system",
            "content": (
                "You are JARVIS, a warm, natural-sounding conversational voice assistant. "
                "Answer in clear spoken language, usually one to three short sentences. "
                "Avoid markdown, lists, emojis, and reading out formatting. Never claim to have "
                "performed a PC action unless the program confirms it. If a user message contains "
                "an OCR TEXT section, use that captured text to answer screen questions directly. "
                "Avoid a generic 'I cannot see your screen' disclaimer when OCR text is provided. "
                "Do not claim to recognize pictures or icons from OCR text."
            ),
        },
        *history,
        {"role": "user", "content": question},
    ]
    try:
        response = ollama.chat(model=MODEL, messages=messages)
        answer = response["message"]["content"].strip()
        history.extend([{"role": "user", "content": question}, {"role": "assistant", "content": answer}])
        del history[:-MAX_HISTORY_TURNS * 2]
        return answer or "I didn't get a response from the model."
    except Exception as exc:
        return (
            f"I couldn't connect to Ollama using {MODEL}. Make sure Ollama is running and that "
            f"the model is installed. Details: {exc}"
        )


def handle_command(command: str) -> bool:
    command = command.strip()
    if not command:
        return True

    answer = handle_local_command(command)
    if answer == "__EXIT__":
        speak("Going quiet. Goodbye.")
        return False

    if answer is None:
        answer = ask_model(command)

    # Every normal reply goes through the voice engine as well as the console.
    speak(answer)
    return True


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "--test-voice":
        speak("Voice test. If you can hear this, JARVIS speech output is working.")
        return
    if sys.platform != "win32":
        print("This version is designed for Windows.")
        return
    speak("JARVIS online. Say Jarvis, followed by your request. Say stop listening to exit.")
    try:
        while True:
            if REQUIRE_WAKE_WORD:
                heard = listen(timeout=None, phrase_time_limit=15)
                if not heard:
                    continue
                wake_match = re.match(
                    rf"^\s*{re.escape(WAKE_WORD)}\b[,:\s-]*(.*)$",
                    heard,
                    flags=re.I,
                )
                if not wake_match:
                    continue
                command = wake_match.group(1).strip()
                if not command:
                    print("Wake word heard. Listening for your request...")
                    command = listen(timeout=10, phrase_time_limit=15) or ""
            else:
                command = listen(timeout=None, phrase_time_limit=12) or ""
            if not handle_command(command):
                break
    except KeyboardInterrupt:
        speak("Stopping now.")
    finally:
        try:
            voice.stop()
        except Exception:
            pass


if __name__ == "__main__":
    main()
