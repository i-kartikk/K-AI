"""Unified Tool Registry for Kartik's AI (Jarvis-style autonomous desktop agent).

Provides a single registration, discovery, execution, retry, timeout, logging,
and safety layer over native macOS tools, browser tools, MCP tools, and the
existing Freefall desktop controller—preventing duplicate/overlapping controllers.
"""

from __future__ import annotations

import asyncio
import inspect
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable

# Patterns that must never execute without explicit user confirmation.
DESTRUCTIVE_SHELL_RE = re.compile(
    r"(?:\brm\s+-[a-z]*r[a-z]*f\b|\brm\s+-[a-z]*f[a-z]*r\b|\brm\s+/\s*$"
    r"|\bmkfs\b|\bdd\s+if=|\bshutdown\b|\breboot\b|\bsudo\s+rm\b"
    r"|:\(\)\s*\{\s*:\|:&\s*\};:|\bchmod\s+-R\s+777\s+/)",
    re.IGNORECASE,
)
SECRET_KEY_RE = re.compile(
    r"(?:sk-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{20,}|ghp_[A-Za-z0-9]{20,}|Bearer\s+[A-Za-z0-9._-]{20,})"
)


def redact_secrets(text: str) -> str:
    return SECRET_KEY_RE.sub("[REDACTED]", text or "")


@dataclass(frozen=True)
class ToolDef:
    name: str
    description: str
    category: str
    fn: Callable[..., Any]
    requires_confirm: bool = False
    timeout_s: float = 10.0
    retries: int = 1
    parameters: dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolResult:
    tool: str
    ok: bool
    data: Any = None
    error: str = ""
    elapsed_ms: float = 0.0
    attempts: int = 1
    needs_confirm: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "ok": self.ok,
            "data": self.data,
            "error": redact_secrets(self.error),
            "elapsed_ms": round(self.elapsed_ms, 1),
            "attempts": self.attempts,
            "needs_confirm": self.needs_confirm,
        }


class ToolRegistry:
    """Single source of truth for discovering and invoking agent tools safely."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolDef] = {}
        self.logs: list[dict[str, Any]] = []

    def register(
        self,
        name: str,
        description: str,
        category: str,
        fn: Callable[..., Any],
        *,
        requires_confirm: bool = False,
        timeout_s: float = 10.0,
        retries: int = 1,
        parameters: dict[str, Any] | None = None,
    ) -> None:
        self._tools[name] = ToolDef(
            name=name,
            description=description,
            category=category,
            fn=fn,
            requires_confirm=requires_confirm,
            timeout_s=timeout_s,
            retries=max(0, retries),
            parameters=parameters or {},
        )

    def get(self, name: str) -> ToolDef | None:
        return self._tools.get(name)

    def has(self, name: str) -> bool:
        return name in self._tools

    def names(self) -> list[str]:
        return sorted(self._tools.keys())

    def by_category(self, category: str) -> list[ToolDef]:
        return [t for t in self._tools.values() if t.category == category]

    def describe_all(self) -> list[dict[str, Any]]:
        return [
            {
                "name": t.name,
                "category": t.category,
                "description": t.description,
                "requires_confirm": t.requires_confirm,
                "timeout_s": t.timeout_s,
            }
            for t in sorted(self._tools.values(), key=lambda x: (x.category, x.name))
        ]

    def _log(self, entry: dict[str, Any]) -> None:
        self.logs.append(entry)
        if len(self.logs) > 200:
            self.logs = self.logs[-200:]

    async def invoke(
        self,
        _tool_name: str,
        *,
        confirmed: bool = False,
        timeout_s: float | None = None,
        **kwargs: Any,
    ) -> ToolResult:
        name = _tool_name
        tool = self._tools.get(name)
        if tool is None:
            res = ToolResult(tool=name, ok=False, error=f"unknown tool: {name}")
            self._log({"ts": round(time.time(), 2), **res.to_dict()})
            return res

        if tool.requires_confirm and not confirmed:
            res = ToolResult(
                tool=name,
                ok=False,
                needs_confirm=True,
                error=f"confirmation required before running {name}",
            )
            self._log({"ts": round(time.time(), 2), **res.to_dict()})
            return res

        limit = timeout_s if timeout_s is not None else tool.timeout_s
        t0 = time.perf_counter()
        last_err = ""
        attempts = 0
        for attempt in range(tool.retries + 1):
            attempts = attempt + 1
            try:
                if inspect.iscoroutinefunction(tool.fn):
                    coro = tool.fn(**kwargs)
                    data = await asyncio.wait_for(coro, timeout=limit)
                else:
                    data = await asyncio.wait_for(asyncio.to_thread(tool.fn, **kwargs), timeout=limit)
                res = ToolResult(
                    tool=name,
                    ok=True,
                    data=data,
                    elapsed_ms=(time.perf_counter() - t0) * 1000,
                    attempts=attempts,
                )
                self._log({"ts": round(time.time(), 2), **res.to_dict()})
                return res
            except asyncio.TimeoutError:
                last_err = f"timeout after {limit}s"
            except Exception as exc:
                last_err = redact_secrets(f"{type(exc).__name__}: {exc}")

        res = ToolResult(
            tool=name,
            ok=False,
            error=last_err,
            elapsed_ms=(time.perf_counter() - t0) * 1000,
            attempts=attempts,
        )
        self._log({"ts": round(time.time(), 2), **res.to_dict()})
        return res
