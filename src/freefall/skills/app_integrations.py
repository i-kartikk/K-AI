"""Additional macOS app integrations, checkpoints, and CAPTCHA human-handoff guard."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from ..capture.browser_dom import read_browser_dom
from .registry import ToolRegistry

CHECKPOINTS_PATH = Path.home() / ".freefall" / "checkpoints.json"
CAPTCHA_RE = re.compile(
    r"\b(?:recaptcha|hcaptcha|cloudflare\s+turnstile|verify\s+you\s+are\s+human|i\s+am\s+not\s+a\s+robot)\b",
    re.IGNORECASE,
)


def _osascript(script: str, timeout: float = 6.0) -> str:
    if sys.platform != "darwin":
        return ""
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout, check=False)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or f"osascript exited {r.returncode}")
    return r.stdout.strip()


def notes_create(title: str, body: str = "") -> dict[str, Any]:
    safe_title = title.replace('"', '\\"')
    safe_body = (body or title).replace('"', '\\"').replace("\n", "<br>")
    script = (
        'tell application "Notes"\n'
        "  activate\n"
        f'  make new note at folder "Notes" with properties {{name:"{safe_title}", body:"{safe_body}"}}\n'
        "end tell"
    )
    _osascript(script)
    return {"created": True, "title": title}


def notes_search(query: str, limit: int = 10) -> list[str]:
    safe = query.replace('"', '\\"')
    script = (
        'tell application "Notes"\n'
        f'  set hits to name of (notes whose name contains "{safe}")\n'
        "  return hits\n"
        "end tell"
    )
    raw = _osascript(script)
    return [n.strip() for n in raw.split(",") if n.strip()][:limit]


def spotify_status() -> dict[str, Any]:
    if sys.platform != "darwin":
        return {"running": False}
    script = (
        'tell application "System Events" to set isRun to (name of processes) contains "Spotify"\n'
        "if not isRun then return \"not_running\"\n"
        'tell application "Spotify" to return (player state as text) & "||" & (name of current track as text) & "||" & (artist of current track as text)'
    )
    raw = _osascript(script)
    if raw == "not_running":
        return {"running": False, "state": "stopped"}
    parts = raw.split("||")
    return {
        "running": True,
        "state": parts[0] if parts else "",
        "track": parts[1] if len(parts) > 1 else "",
        "artist": parts[2] if len(parts) > 2 else "",
    }


def spotify_control(action: str = "pause") -> dict[str, Any]:
    mapping = {"play": "play", "pause": "pause", "next": "next track", "previous": "previous track"}
    cmd = mapping.get(action.strip().lower())
    if not cmd:
        raise ValueError(f"unsupported spotify action: {action}")
    _osascript(f'tell application "Spotify" to {cmd}')
    return {"action": action}


def vscode_open_project(path: str) -> dict[str, Any]:
    p = Path(path).expanduser()
    if not p.exists():
        raise FileNotFoundError(str(p))
    r = subprocess.run(["open", "-a", "Visual Studio Code", str(p)], capture_output=True, text=True, timeout=5.0, check=False)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "could not open project in VS Code")
    return {"opened": str(p), "app": "Visual Studio Code"}


def slack_open(channel_or_query: str = "") -> dict[str, Any]:
    r = subprocess.run(["open", "-a", "Slack"], capture_output=True, text=True, timeout=5.0, check=False)
    if r.returncode != 0:
        # Cleanly fall back to Slack web if the desktop app is not installed.
        subprocess.run(["open", "https://app.slack.com"], capture_output=True, text=True, timeout=5.0, check=False)
        return {"opened": "https://app.slack.com", "query": channel_or_query, "sent": False}
    return {"opened": "Slack", "query": channel_or_query, "sent": False}


def whatsapp_open_chat(contact: str = "") -> dict[str, Any]:
    r = subprocess.run(["open", "-a", "WhatsApp"], capture_output=True, text=True, timeout=5.0, check=False)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "could not open WhatsApp")
    return {"opened": "WhatsApp", "contact": contact, "sent": False}


def calendar_tomorrow() -> list[str]:
    if sys.platform != "darwin":
        return []
    script = (
        "set startD to (current date) + (24 * 60 * 60)\n"
        "set time of startD to 0\n"
        "set endD to startD + (24 * 60 * 60)\n"
        "set out to {}\n"
        'tell application "Calendar"\n'
        "  repeat with c in calendars\n"
        "    try\n"
        "      repeat with e in (events of c whose start date ≥ startD and start date < endD)\n"
        "        set end of out to (summary of e as text)\n"
        "      end repeat\n"
        "    end try\n"
        "  end repeat\n"
        "end tell\n"
        "return out"
    )
    raw = _osascript(script, timeout=8.0)
    return [x.strip() for x in raw.split(",") if x.strip()]


def browser_check_captcha(browser: str = "Google Chrome") -> dict[str, Any]:
    dom = read_browser_dom(browser)
    hit = bool(dom and CAPTCHA_RE.search(dom))
    return {
        "browser": browser,
        "captcha_detected": hit,
        "action": "request_human_intervention" if hit else "continue",
    }


def task_save_checkpoint(task_id: str, instruction: str, completed_steps: list[str], next_step: str = "", path: str | None = None) -> dict[str, Any]:
    target = Path(path).expanduser() if path else CHECKPOINTS_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    data: dict[str, Any] = {}
    if target.exists():
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
    data[task_id] = {
        "instruction": instruction,
        "completed_steps": list(completed_steps),
        "next_step": next_step,
        "saved_at": round(time.time(), 1),
    }
    target.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return {"task_id": task_id, "saved": True, "path": str(target)}


def task_resume_checkpoint(task_id: str, path: str | None = None) -> dict[str, Any]:
    target = Path(path).expanduser() if path else CHECKPOINTS_PATH
    if not target.exists():
        return {"found": False, "task_id": task_id}
    data = json.loads(target.read_text(encoding="utf-8"))
    item = data.get(task_id)
    if not item:
        return {"found": False, "task_id": task_id}
    return {"found": True, "task_id": task_id, **item}


def register_app_integration_tools(reg: ToolRegistry) -> None:
    reg.register("notes.create", "Create a new macOS Note in Apple Notes.", "app-control", notes_create)
    reg.register("notes.search", "Search Apple Notes titles by keyword.", "app-control", notes_search)
    reg.register("spotify.status", "Get current Spotify track, artist, and playback state.", "voice-assistant", spotify_status)
    reg.register("spotify.control", "Control Spotify playback (play, pause, next, previous).", "voice-assistant", spotify_control)
    reg.register("vscode.open_project", "Open a local project folder in Visual Studio Code.", "app-control", vscode_open_project)
    reg.register("slack.open", "Open Slack (desktop app or web fallback) without sending.", "app-control", slack_open)
    reg.register("whatsapp.open_chat", "Open WhatsApp Desktop for a contact without auto-sending.", "app-control", whatsapp_open_chat)
    reg.register("calendar.tomorrow", "List tomorrow's macOS Calendar events.", "calendar-management", calendar_tomorrow)
    reg.register("browser.check_captcha", "Detect CAPTCHA/anti-bot gates and request human intervention (never bypasses).", "browser-automation", browser_check_captcha)
    reg.register("task.save_checkpoint", "Save stateful progress for resuming an interrupted task.", "task-planning", task_save_checkpoint)
    reg.register("task.resume_checkpoint", "Load a previously saved task checkpoint.", "task-planning", task_resume_checkpoint)
