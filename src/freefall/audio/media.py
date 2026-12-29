"""Pause background video/audio safely on macOS when the user wakes Freefall.

Uses targeted, pause-only AppleScript checks (never a blind Play/Pause toggle,
so paused media is never accidentally started). Runs off the event loop so
voice capture never stalls.
"""

from __future__ import annotations

import re
import subprocess
import sys

WAKE_PHRASE_RE = re.compile(
    r"\b(?:(?:hey|hi|ok|okay)\s+)?(?:super|kartik(?:'s)?\s+ai|case[\s-]+ai|freefall)\b",
    re.IGNORECASE,
)


def is_wake_phrase(text: str) -> bool:
    """True when `text` contains a Freefall / Case AI wake phrase."""
    if not text:
        return False
    return bool(WAKE_PHRASE_RE.search(text))


_JS_PAUSE = "document.querySelectorAll('video,audio').forEach(function(m){if(!m.paused)m.pause();});"
_CHROMIUM_BROWSERS = (
    "Google Chrome",
    "Brave Browser",
    "Arc",
    "Microsoft Edge",
    "Vivaldi",
    "Opera",
    "Chromium",
)

_PAUSE_SCRIPTS: dict[str, str] = {
    "Music": 'tell application "Music" to if player state is playing then pause',
    "Spotify": 'tell application "Spotify" to if player state is playing then pause',
    "VLC": 'tell application "VLC" to if playing then pause',
    "Safari": (
        'tell application "Safari" to repeat with w in windows\n'
        "  try\n"
        f'    do JavaScript "{_JS_PAUSE}" in current tab of w\n'
        "  end try\n"
        "end repeat"
    ),
    **{
        name: (
            f'tell application "{name}" to repeat with w in windows\n'
            "  try\n"
            f'    execute active tab of w javascript "{_JS_PAUSE}"\n'
            "  end try\n"
            "end repeat"
        )
        for name in _CHROMIUM_BROWSERS
    },
}


def _running_apps() -> set[str]:
    if sys.platform != "darwin":
        return set()
    try:
        r = subprocess.run(
            ["osascript", "-e", 'tell application "System Events" to get name of every application process'],
            capture_output=True,
            text=True,
            timeout=1.5,
            check=False,
        )
        if r.returncode != 0:
            return set()
        return {name.strip() for name in r.stdout.split(",") if name.strip()}
    except Exception:
        return set()


def pause_background_media() -> list[str]:
    """Pause any playing media in known macOS apps without toggling paused ones."""
    if sys.platform != "darwin":
        return []
    running = _running_apps()
    paused: list[str] = []
    for app_name, script in _PAUSE_SCRIPTS.items():
        if app_name not in running:
            continue
        try:
            r = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True,
                text=True,
                timeout=1.5,
                check=False,
            )
            if r.returncode == 0:
                paused.append(app_name)
        except Exception:
            continue
    return paused
