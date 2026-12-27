"""Multi-browser automation tools for Kartik's AI (Chrome, Brave, Arc, Edge, Vivaldi, Opera, Safari).

Reuses the existing read-only DOM snapshot reader (`capture.browser_dom`) and
media pause helper (`audio.media`) rather than introducing a duplicate browser controller.
"""

from __future__ import annotations

import subprocess
import sys
import urllib.parse
from typing import Any

from ..audio.media import pause_background_media
from ..capture.browser_dom import read_browser_dom
from .registry import ToolRegistry

SEARCH_ENGINES: dict[str, str] = {
    "google": "https://www.google.com/search?q={q}",
    "youtube": "https://www.youtube.com/results?search_query={q}",
    "github": "https://github.com/search?q={q}",
    "wikipedia": "https://en.wikipedia.org/wiki/Special:Search?search={q}",
    "bing": "https://www.bing.com/search?q={q}",
    "duckduckgo": "https://duckduckgo.com/?q={q}",
}


def _osascript(script: str, timeout: float = 5.0) -> str:
    if sys.platform != "darwin":
        return ""
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout, check=False)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or f"osascript exited {r.returncode}")
    return r.stdout.strip()


def build_search_url(query: str, engine: str = "google") -> str:
    tpl = SEARCH_ENGINES.get((engine or "google").strip().lower(), SEARCH_ENGINES["google"])
    return tpl.format(q=urllib.parse.quote_plus(query.strip()))


def browser_open_url(url: str, browser: str = "Google Chrome") -> dict[str, Any]:
    target = url.strip()
    if not target.startswith(("http://", "https://")):
        target = "https://" + target
    r = subprocess.run(["open", "-a", browser, target], capture_output=True, text=True, timeout=5.0, check=False)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or f"could not open {target} in {browser}")
    return {"browser": browser, "url": target}


def browser_search(query: str, engine: str = "google", browser: str = "Google Chrome") -> dict[str, Any]:
    url = build_search_url(query, engine=engine)
    return {**browser_open_url(url, browser=browser), "query": query, "engine": engine}


def browser_read_dom(browser: str = "Google Chrome") -> dict[str, Any]:
    dom = read_browser_dom(browser)
    return {"browser": browser, "dom": dom, "has_dom": bool(dom)}


def browser_list_tabs(browser: str = "Google Chrome") -> list[dict[str, Any]]:
    if sys.platform != "darwin":
        return []
    safe = browser.replace('"', '\\"')
    if browser.strip().lower() == "safari":
        script = (
            'tell application "Safari" to set out to {}\n'
            'tell application "Safari" to repeat with t in tabs of front window\n'
            '  set end of out to (name of t & " || " & URL of t)\n'
            'end repeat\n'
            'return out'
        )
    else:
        script = (
            f'tell application "{safe}"\n'
            "  set out to {}\n"
            "  repeat with t in tabs of front window\n"
            '    set end of out to (title of t & " || " & URL of t)\n'
            "  end repeat\n"
            "  return out\n"
            "end tell"
        )
    raw = _osascript(script)
    tabs: list[dict[str, Any]] = []
    for item in raw.split(","):
        parts = item.split("||", 1)
        if len(parts) == 2:
            tabs.append({"title": parts[0].strip(), "url": parts[1].strip()})
    return tabs


def browser_new_tab(url: str = "", browser: str = "Google Chrome") -> dict[str, Any]:
    if url:
        return browser_open_url(url, browser=browser)
    safe = browser.replace('"', '\\"')
    if browser.strip().lower() == "safari":
        _osascript('tell application "Safari" to make new tab at end of tabs of front window')
    else:
        _osascript(f'tell application "{safe}" to make new tab at end of tabs of front window')
    return {"browser": browser, "new_tab": True}


def browser_close_tab(browser: str = "Google Chrome") -> dict[str, Any]:
    safe = browser.replace('"', '\\"')
    if browser.strip().lower() == "safari":
        _osascript('tell application "Safari" to close current tab of front window')
    else:
        _osascript(f'tell application "{safe}" to close active tab of front window')
    return {"browser": browser, "closed": True}


def browser_pause_media() -> dict[str, Any]:
    paused = pause_background_media()
    return {"paused": paused}


def register_browser_tools(reg: ToolRegistry) -> None:
    reg.register("browser.open_url", "Open an HTTP/HTTPS URL in Chrome, Safari, or another browser.", "browser-automation", browser_open_url, retries=0)
    reg.register("browser.search", "Search Google, YouTube, GitHub, Wikipedia, Bing, or DuckDuckGo.", "web-search", browser_search, retries=0)
    reg.register("browser.read_dom", "Read active webpage URL, title, and interactive HTML/DOM elements.", "browser-automation", browser_read_dom, retries=1)
    reg.register("browser.list_tabs", "List tabs in the frontmost browser window.", "browser-automation", browser_list_tabs, retries=1)
    reg.register("browser.new_tab", "Open a new browser tab (optionally with a URL).", "browser-automation", browser_new_tab, retries=0)
    reg.register("browser.close_tab", "Close the active browser tab.", "browser-automation", browser_close_tab, retries=0)
    reg.register("media.pause_all", "Pause any playing video/audio across browsers, Music, Spotify, and VLC.", "voice-assistant", browser_pause_media, retries=0)
