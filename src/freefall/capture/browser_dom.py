"""Fast, read-only active browser DOM/HTML snapshot for Chrome and Safari on macOS.

Gives the planner exact interactive webpage elements (search bars, ChatGPT/Claude/Gemini
prompt boxes, contenteditable fields, buttons, links, placeholders, aria-labels) with
viewport center coordinates so web actions hit the right element quickly and reliably.

Password inputs (`input[type="password"]`) are strictly skipped. Silently returns ""
when not on a browser or when "Allow JavaScript from Apple Events" is disabled.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time

CACHE_TTL_S = 1.0
TIMEOUT_S = 0.6
MAX_ELEMENTS = 45
MAX_LABEL_CHARS = 70

_CHROMIUM_APPS = {
    "google chrome": "Google Chrome",
    "chrome": "Google Chrome",
    "chromium": "Chromium",
    "brave browser": "Brave Browser",
    "brave": "Brave Browser",
    "microsoft edge": "Microsoft Edge",
    "edge": "Microsoft Edge",
    "msedge": "Microsoft Edge",
    "arc": "Arc",
    "vivaldi": "Vivaldi",
    "opera": "Opera",
}
_BROWSER_APPS = {**_CHROMIUM_APPS, "safari": "Safari"}

_DOM_JS = (
    "(function(){"
    "var sels='input,textarea,button,a[href],[role=button],[role=textbox],[role=searchbox],[contenteditable=true]';"
    "var els=document.querySelectorAll(sels);"
    "var out=[];"
    "var vw=window.innerWidth||1,vh=window.innerHeight||1;"
    "for(var i=0;i<els.length&&out.length<" + str(MAX_ELEMENTS) + ";i++){"
    "var el=els[i];"
    "var t=(el.tagName||'').toLowerCase();"
    "var tp=(el.getAttribute('type')||'').toLowerCase();"
    "if(tp==='password'||tp==='hidden')continue;"
    "var r=el.getBoundingClientRect();"
    "if(r.width<6||r.height<6||r.bottom<0||r.top>vh||r.right<0||r.left>vw)continue;"
    "var st=window.getComputedStyle(el);"
    "if(st.visibility==='hidden'||st.display==='none'||parseFloat(st.opacity)===0)continue;"
    "var lbl=(el.getAttribute('aria-label')||el.getAttribute('placeholder')||el.innerText||el.value||el.getAttribute('title')||el.getAttribute('name')||'').replace(/\\s+/g,' ').trim();"
    "if(lbl.length>" + str(MAX_LABEL_CHARS) + ")lbl=lbl.slice(0," + str(MAX_LABEL_CHARS) + ");"
    "if(!lbl&&t==='a')continue;"
    "var role=el.getAttribute('role')||'';"
    "var ce=el.getAttribute('contenteditable')==='true';"
    "out.push({tag:t,type:tp,role:role,ce:ce,label:lbl,x:Math.round(r.left+r.width/2),y:Math.round(r.top+r.height/2)});"
    "}"
    "return JSON.stringify({url:location.href.slice(0,120),title:(document.title||'').slice(0,80),vw:vw,vh:vh,els:out});"
    "})()"
)

_cache: dict[str, tuple[float, str]] = {}


def _canonical_browser(app: str | None) -> str | None:
    if not app:
        return None
    return _BROWSER_APPS.get(app.strip().casefold())


def _applescript(browser: str) -> str:
    js_escaped = _DOM_JS.replace("\\", "\\\\").replace('"', '\\"')
    if browser == "Safari":
        return f'tell application "Safari" to do JavaScript "{js_escaped}" in current tab of front window'
    return f'tell application "{browser}" to execute active tab of front window javascript "{js_escaped}"'


def format_dom_snapshot(raw: str) -> str:
    """Format JSON returned by `_DOM_JS` into compact context lines."""
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return ""
    if not isinstance(data, dict):
        return ""
    url = str(data.get("url") or "").strip()
    title = str(data.get("title") or "").strip()
    vw, vh = data.get("vw") or 0, data.get("vh") or 0
    els = data.get("els") or []
    if not url and not els:
        return ""
    header = f"URL: {url}"
    if title:
        header += f" | Title: {title}"
    if vw and vh:
        header += f" | Viewport: {vw}x{vh}"
    lines = [header]
    for el in els[:MAX_ELEMENTS]:
        if not isinstance(el, dict):
            continue
        tag = str(el.get("tag") or "el")
        parts = [tag]
        if el.get("type"):
            parts.append(f"[{el['type']}]")
        if el.get("role"):
            parts.append(f"role={el['role']}")
        if el.get("ce"):
            parts.append("contenteditable")
        label = str(el.get("label") or "").replace('"', "'")
        if label:
            parts.append(f'"{label}"')
        x, y = el.get("x", 0), el.get("y", 0)
        lines.append(f"- {' '.join(parts)} @ {x},{y}")
    return "\n".join(lines)


def read_browser_dom(app: str | None) -> str:
    """Return a compact, read-only DOM/HTML snapshot for the active browser tab, or ""."""
    if sys.platform != "darwin":
        return ""
    browser = _canonical_browser(app)
    if browser is None:
        return ""
    now = time.monotonic()
    hit = _cache.get(browser)
    if hit and now - hit[0] < CACHE_TTL_S:
        return hit[1]
    try:
        r = subprocess.run(
            ["osascript", "-e", _applescript(browser)],
            capture_output=True,
            text=True,
            timeout=TIMEOUT_S,
            check=False,
        )
        out = format_dom_snapshot(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else ""
    except Exception:
        out = ""
    _cache[browser] = (now, out)
    return out
