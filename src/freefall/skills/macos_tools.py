"""Native macOS System Control tools for Kartik's AI (no duplicate controllers).

Reuses native macOS tools (osascript/JXA, mdfind, pbcopy/pbpaste, screencapture,
Finder, Mail, Calendar, Terminal) behind strict safety checks and timeouts.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from .registry import DESTRUCTIVE_SHELL_RE, ToolRegistry, redact_secrets


def _run(cmd: list[str], *, timeout: float = 8.0, input_text: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        input=input_text,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _osascript(script: str, timeout: float = 6.0) -> str:
    if sys.platform != "darwin":
        return ""
    r = _run(["osascript", "-e", script], timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or f"osascript exited {r.returncode}")
    return r.stdout.strip()


def app_open(name: str) -> dict[str, Any]:
    r = _run(["open", "-a", name], timeout=5.0)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or f"could not open {name}")
    return {"opened": name}


def app_quit(name: str) -> dict[str, Any]:
    safe = name.replace('"', '\\"')
    _osascript(f'tell application "{safe}" to quit')
    return {"quit": name}


def app_list_running() -> list[str]:
    if sys.platform != "darwin":
        return []
    raw = _osascript('tell application "System Events" to get name of every application process whose background only is false')
    return [p.strip() for p in raw.split(",") if p.strip()]


def window_list(app: str | None = None) -> list[dict[str, Any]]:
    if sys.platform != "darwin":
        return []
    target = f'"{app.replace(chr(34), chr(92) + chr(34))}"' if app else "(first application process whose frontmost is true)"
    script = (
        f'tell application "System Events" to tell process {target}\n'
        "  set out to {}\n"
        "  repeat with w in windows\n"
        "    set end of out to (name of w as text)\n"
        "  end repeat\n"
        "  return out\n"
        "end tell"
    )
    raw = _osascript(script)
    return [{"title": t.strip()} for t in raw.split(",") if t.strip()]


def window_set_state(app: str, state: str = "maximize") -> dict[str, Any]:
    safe = app.replace('"', '\\"')
    if state == "minimize":
        _osascript(f'tell application "{safe}" to try\nset miniaturized of front window to true\nend try')
    elif state == "restore":
        _osascript(f'tell application "{safe}" to try\nset miniaturized of front window to false\nend try')
    else:
        _osascript(
            f'tell application "System Events" to tell process "{safe}"\n'
            "  set frontmost to true\n"
            "  try\n"
            '    set value of attribute "AXFullScreen" of front window to false\n'
            "  end try\n"
            "end tell\n"
            f'tell application "{safe}" to try\n'
            "  set zoomed of front window to true\n"
            "end try"
        )
    return {"app": app, "state": state}


def clipboard_get() -> str:
    if sys.platform != "darwin":
        return ""
    return _run(["pbpaste"], timeout=3.0).stdout


def clipboard_set(text: str) -> dict[str, Any]:
    if sys.platform != "darwin":
        return {"ok": False}
    r = _run(["pbcopy"], timeout=3.0, input_text=text)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "pbcopy failed")
    return {"chars": len(text)}


def volume_get() -> int:
    if sys.platform != "darwin":
        return -1
    raw = _osascript("output volume of (get volume settings)")
    return int(raw) if raw.isdigit() else -1


def volume_set(level: int) -> dict[str, Any]:
    lvl = max(0, min(100, int(level)))
    _osascript(f"set volume output volume {lvl}")
    return {"volume": lvl}


def volume_mute(muted: bool = True) -> dict[str, Any]:
    _osascript(f"set volume output muted {'true' if muted else 'false'}")
    return {"muted": muted}


def file_search(query: str, folder: str | None = None, limit: int = 20) -> list[str]:
    if sys.platform != "darwin":
        return []
    cmd = ["mdfind"]
    if folder:
        cmd.extend(["-onlyin", str(Path(folder).expanduser())])
    cmd.append(f'kMDItemFSName == "*{query}*"cd')
    r = _run(cmd, timeout=5.0)
    return [line.strip() for line in r.stdout.splitlines() if line.strip()][: max(1, min(limit, 50))]


def file_create(path: str, content: str = "") -> dict[str, Any]:
    p = Path(path).expanduser()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return {"path": str(p), "bytes": len(content.encode("utf-8"))}


def file_read(path: str, max_chars: int = 8000) -> str:
    p = Path(path).expanduser()
    return p.read_text(encoding="utf-8", errors="replace")[:max_chars]


def file_move(src: str, dst: str) -> dict[str, Any]:
    s, d = Path(src).expanduser(), Path(dst).expanduser()
    d.parent.mkdir(parents=True, exist_ok=True)
    final = shutil.move(str(s), str(d))
    return {"from": str(s), "to": str(final)}


def file_delete(path: str) -> dict[str, Any]:
    p = Path(path).expanduser()
    if not p.exists():
        raise FileNotFoundError(str(p))
    if p.is_dir():
        shutil.rmtree(p)
    else:
        p.unlink()
    return {"deleted": str(p)}


def downloads_list(limit: int = 20) -> list[dict[str, Any]]:
    dl = Path.home() / "Downloads"
    if not dl.is_dir():
        return []
    entries = sorted(
        (p for p in dl.iterdir() if not p.name.startswith(".")),
        key=lambda x: x.stat().st_mtime,
        reverse=True,
    )
    return [{"name": p.name, "path": str(p), "size": p.stat().st_size} for p in entries[:limit]]


def screenshot_capture(output_path: str | None = None) -> dict[str, Any]:
    out = Path(output_path).expanduser() if output_path else Path.home() / ".freefall" / "last_screenshot.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    r = _run(["screencapture", "-x", str(out)], timeout=6.0)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "screencapture failed")
    return {"path": str(out), "exists": out.exists(), "bytes": out.stat().st_size if out.exists() else 0}


def terminal_run(command: str, timeout: float = 15.0, cwd: str | None = None) -> dict[str, Any]:
    if DESTRUCTIVE_SHELL_RE.search(command):
        raise PermissionError("blocked destructive terminal command")
    r = subprocess.run(
        ["/bin/zsh", "-lc", command],
        cwd=str(Path(cwd).expanduser()) if cwd else None,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    return {
        "returncode": r.returncode,
        "stdout": redact_secrets(r.stdout[:4000]),
        "stderr": redact_secrets(r.stderr[:2000]),
    }


def mail_draft(to: str, subject: str, body: str) -> dict[str, Any]:
    safe_to = to.replace('"', '\\"')
    safe_sub = subject.replace('"', '\\"')
    safe_body = body.replace('"', '\\"')
    script = (
        'tell application "Mail"\n'
        f'  set msg to make new outgoing message with properties {{subject:"{safe_sub}", content:"{safe_body}", visible:true}}\n'
        "  tell msg\n"
        f'    make new to recipient at end of to recipients with properties {{address:"{safe_to}"}}\n'
        "  end tell\n"
        "  activate\n"
        "end tell"
    )
    _osascript(script)
    return {"drafted_to": to, "subject": subject, "sent": False}


def calendar_list_today() -> list[str]:
    if sys.platform != "darwin":
        return []
    script = (
        'set startD to current date\n'
        'set time of startD to 0\n'
        'set endD to startD + (24 * 60 * 60)\n'
        'set out to {}\n'
        'tell application "Calendar"\n'
        '  repeat with c in calendars\n'
        '    try\n'
        '      repeat with e in (events of c whose start date ≥ startD and start date < endD)\n'
        '        set end of out to (summary of e as text)\n'
        '      end repeat\n'
        '    end try\n'
        '  end repeat\n'
        'end tell\n'
        'return out'
    )
    raw = _osascript(script, timeout=8.0)
    return [x.strip() for x in raw.split(",") if x.strip()]


def register_macos_tools(reg: ToolRegistry) -> None:
    reg.register("app.open", "Open or focus a macOS application by name.", "app-control", app_open)
    reg.register("app.quit", "Quit a macOS application by name.", "app-control", app_quit, requires_confirm=True)
    reg.register("app.list", "List visible running macOS applications.", "app-control", app_list_running)
    reg.register("window.list", "List window titles for an app or frontmost app.", "window-management", window_list)
    reg.register("window.set_state", "Minimize, restore, or maximize a window.", "window-management", window_set_state)
    reg.register("clipboard.get", "Read current macOS clipboard text.", "macos", clipboard_get)
    reg.register("clipboard.set", "Copy text to the macOS clipboard.", "macos", clipboard_set)
    reg.register("volume.get", "Read current system output volume (0-100).", "macos", volume_get)
    reg.register("volume.set", "Set system output volume (0-100).", "macos", volume_set)
    reg.register("volume.mute", "Mute or unmute system output audio.", "macos", volume_mute)
    reg.register("file.search", "Search local files using macOS Spotlight (mdfind).", "file-management", file_search)
    reg.register("file.create", "Create or write a UTF-8 file.", "file-management", file_create)
    reg.register("file.read", "Read text from a local file.", "file-management", file_read)
    reg.register("file.move", "Move or rename a local file or folder.", "file-management", file_move)
    reg.register("file.delete", "Delete a local file or folder (requires confirmation).", "file-management", file_delete, requires_confirm=True)
    reg.register("downloads.list", "List recent files in ~/Downloads.", "download-management", downloads_list)
    reg.register("screen.capture", "Capture a screenshot to disk via macOS screencapture.", "screen-understanding", screenshot_capture)
    reg.register("terminal.run", "Run a shell command with secret redaction & destructive-command guard (requires confirmation).", "terminal-control", terminal_run, requires_confirm=True, timeout_s=20.0, retries=0)
    reg.register("mail.draft", "Create a Mail.app draft without sending.", "email-management", mail_draft)
    reg.register("calendar.today", "List today's macOS Calendar events.", "calendar-management", calendar_list_today)
