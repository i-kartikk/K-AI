"""Structured Interaction Debugger for Kartik's AI.

Records every click, keystroke, and navigation verification cycle to
`~/.freefall/debug_interactions.jsonl` (secrets redacted) so failures can be
inspected precisely instead of guessing why an action missed.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .registry import redact_secrets

DEFAULT_DEBUG_PATH = Path.home() / ".freefall" / "debug_interactions.jsonl"


@dataclass
class InteractionRecord:
    target: str
    detection_method: str
    coords: tuple[float, float] | None
    mouse_action: str = ""
    keyboard_action: str = ""
    before_state: str = ""
    after_state: str = ""
    expected_state: str = ""
    actual_state: str = ""
    before_screenshot: str = ""
    after_screenshot: str = ""
    ok: bool = False
    retries: int = 0
    error: str = ""
    ts: float = field(default_factory=lambda: round(time.time(), 3))

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["error"] = redact_secrets(str(d.get("error") or ""))
        d["keyboard_action"] = redact_secrets(str(d.get("keyboard_action") or ""))
        return d


class InteractionDebugger:
    def __init__(self, path: str | Path | None = None, *, enabled: bool = True, max_entries: int = 200) -> None:
        self.path = Path(path).expanduser() if path else DEFAULT_DEBUG_PATH
        self.enabled = enabled
        self.max_entries = max_entries
        self.records: list[InteractionRecord] = []

    def record(self, rec: InteractionRecord) -> None:
        if not self.enabled:
            return
        self.records.append(rec)
        if len(self.records) > self.max_entries:
            self.records = self.records[-self.max_entries :]
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec.to_dict()) + "\n")
        except OSError:
            pass

    def recent_failures(self, limit: int = 10) -> list[dict[str, Any]]:
        fails = [r.to_dict() for r in self.records if not r.ok]
        return fails[-limit:]

    def summary(self) -> dict[str, Any]:
        total = len(self.records)
        ok = sum(1 for r in self.records if r.ok)
        return {
            "total": total,
            "succeeded": ok,
            "failed": total - ok,
            "success_rate": round((ok / total) * 100, 1) if total else 0.0,
        }
