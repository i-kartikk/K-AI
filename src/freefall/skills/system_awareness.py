"""System awareness & file intelligence tools for Kartik's AI (Jarvis upgrade)."""

from __future__ import annotations

import datetime as _dt
import hashlib
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any

from .registry import ToolRegistry


def system_time() -> dict[str, Any]:
    """Return the Mac's current local date, time, weekday, and timezone."""
    now = _dt.datetime.now().astimezone()
    tz_name = now.tzname() or "local"
    offset = now.strftime("%z")
    utc_offset = f"{offset[:3]}:{offset[3:]}" if len(offset) == 5 else offset
    return {
        "iso": now.isoformat(timespec="seconds"),
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%H:%M:%S"),
        "time_12h": now.strftime("%I:%M %p").lstrip("0"),
        "weekday": now.strftime("%A"),
        "timezone": tz_name,
        "utc_offset": utc_offset,
        "formatted": f"{now.strftime('%A, %B %d, %Y')} at {now.strftime('%I:%M %p').lstrip('0')} {tz_name} (UTC{utc_offset})",
    }


def system_battery() -> dict[str, Any]:
    if sys.platform != "darwin":
        return {"supported": False}
    r = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=3.0, check=False)
    out = r.stdout.strip()
    percent = -1
    for tok in out.replace(";", " ").split():
        if tok.endswith("%") and tok[:-1].isdigit():
            percent = int(tok[:-1])
            break
    charging = "charging" in out.lower() or "ac power" in out.lower()
    return {"percent": percent, "charging": charging, "raw": out}


def system_disk(path: str = "/") -> dict[str, Any]:
    usage = shutil.disk_usage(path)
    gb = 1024**3
    return {
        "path": path,
        "total_gb": round(usage.total / gb, 1),
        "used_gb": round(usage.used / gb, 1),
        "free_gb": round(usage.free / gb, 1),
        "percent_used": round((usage.used / max(1, usage.total)) * 100, 1),
    }


def system_network() -> dict[str, Any]:
    try:
        sock = socket.create_connection(("1.1.1.1", 443), timeout=1.2)
        sock.close()
        return {"online": True}
    except OSError:
        return {"online": False}


def system_displays() -> list[dict[str, Any]]:
    if sys.platform != "darwin":
        return []
    try:
        import Quartz

        err, ids, count = Quartz.CGGetActiveDisplayList(8, None, None)
        if err != 0:
            return []
        out = []
        for did in ids[:count]:
            b = Quartz.CGDisplayBounds(did)
            out.append({"display_id": int(did), "width": int(b.size.width), "height": int(b.size.height), "x": int(b.origin.x), "y": int(b.origin.y)})
        return out
    except Exception:
        return []


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def files_find_duplicates(folder: str | None = None, extension: str = "") -> list[dict[str, Any]]:
    root = Path(folder).expanduser() if folder else Path.home() / "Downloads"
    if not root.is_dir():
        return []
    ext = extension.strip().lower()
    if ext and not ext.startswith("."):
        ext = "." + ext
    by_size: dict[int, list[Path]] = {}
    for p in root.iterdir():
        if not p.is_file() or p.name.startswith("."):
            continue
        if ext and p.suffix.lower() != ext:
            continue
        try:
            sz = p.stat().st_size
        except OSError:
            continue
        by_size.setdefault(sz, []).append(p)
    groups: list[dict[str, Any]] = []
    for sz, paths in by_size.items():
        if len(paths) < 2 or sz == 0:
            continue
        by_hash: dict[str, list[str]] = {}
        for p in paths:
            try:
                digest = _sha256(p)
                by_hash.setdefault(digest, []).append(str(p))
            except OSError:
                continue
        for digest, dupes in by_hash.items():
            if len(dupes) > 1:
                groups.append({"size_bytes": sz, "sha256": digest[:12], "files": sorted(dupes)})
    return groups


def files_latest(query: str = "", folder: str | None = None, limit: int = 5) -> list[dict[str, Any]]:
    root = Path(folder).expanduser() if folder else Path.home() / "Downloads"
    if not root.is_dir():
        return []
    q = query.strip().lower()
    matches = []
    for p in root.iterdir():
        if not p.is_file() or p.name.startswith("."):
            continue
        if q and q not in p.name.lower():
            continue
        try:
            st = p.stat()
            matches.append((st.st_mtime, {"name": p.name, "path": str(p), "size_bytes": st.st_size}))
        except OSError:
            continue
    matches.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in matches[: max(1, min(limit, 25))]]


def register_system_awareness_tools(reg: ToolRegistry) -> None:
    from ..memory import forget_memory, list_memories, recall_memories, save_memory

    reg.register("system.time", "Get the Mac's current local date, time, weekday, and timezone.", "computer-use", system_time, retries=1)
    reg.register("system.battery", "Check Mac battery percentage and charging state.", "screen-understanding", system_battery)
    reg.register("system.disk", "Check disk usage and free space.", "file-management", system_disk)
    reg.register("system.network", "Check whether internet connectivity is online or offline.", "computer-use", system_network)
    reg.register("system.displays", "List active monitors and their bounds.", "window-management", system_displays)
    reg.register("files.find_duplicates", "Find duplicate files (e.g. PDFs) by SHA-256 content hash.", "file-management", files_find_duplicates)
    reg.register("files.latest", "Find the most recently modified files matching an optional name query.", "download-management", files_latest)
    reg.register("memory.save", "Persist a fact or note the user asked Kartik's AI to remember across restarts.", "memory-management", save_memory, retries=0)
    reg.register("memory.recall", "Search saved user memories by keywords (or return recent memories).", "memory-management", recall_memories, retries=1)
    reg.register("memory.list", "List all saved user memories.", "memory-management", list_memories, retries=1)
    reg.register("memory.forget", "Delete a saved user memory by id or keyword.", "memory-management", forget_memory, retries=0)
