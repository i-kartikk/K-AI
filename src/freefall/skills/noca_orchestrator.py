"""NOCA-inspired Orchestrator, Profiles, Plan Validator, and SQLite Task Store.

Inherits core command-orchestration architecture from NVIDIA/NOCA
(https://github.com/NVIDIA/NOCA, Apache-2.0) directly inside Kartik's AI—
without bundling Go/OpenShell/Multipass VM containers:

  - Explicit TaskState lifecycle with validated transitions
    (planning -> running -> pausing/paused/awaiting_input -> succeeded/failed/stopped)
  - Typed execution profiles (computer_use, browser_use, terminal_use, memory_use)
  - Plan DAG validation (unknown tool, missing dependency, cycle rejection)
  - Lightweight argument repair (safe string->int/bool normalization)
  - Local SQLite task & event store (`~/.freefall/noca_tasks.sqlite`, gitignored)
  - Pause, stop, status, events, and resume from the exact first unfinished step
    (never re-running already verified steps)
  - Strict assessor check before marking any task `succeeded`
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import json
import sqlite3
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from .registry import ToolRegistry, ToolResult

NOCA_DB_PATH = Path.home() / ".freefall" / "noca_tasks.sqlite"


class TaskState(str, Enum):
    PLANNING = "planning"
    RUNNING = "running"
    PAUSING = "pausing"
    PAUSED = "paused"
    AWAITING_INPUT = "awaiting_input"
    INTERRUPTED = "interrupted"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    STOPPED = "stopped"


FINAL_STATES: frozenset[TaskState] = frozenset({TaskState.SUCCEEDED, TaskState.FAILED, TaskState.STOPPED})

ALLOWED_TRANSITIONS: dict[TaskState, frozenset[TaskState]] = {
    TaskState.PLANNING: frozenset({TaskState.RUNNING, TaskState.PAUSING, TaskState.PAUSED, TaskState.AWAITING_INPUT, TaskState.INTERRUPTED, TaskState.FAILED, TaskState.STOPPED}),
    TaskState.RUNNING: frozenset({TaskState.PLANNING, TaskState.PAUSING, TaskState.PAUSED, TaskState.AWAITING_INPUT, TaskState.INTERRUPTED, TaskState.SUCCEEDED, TaskState.FAILED, TaskState.STOPPED}),
    TaskState.PAUSING: frozenset({TaskState.PAUSED, TaskState.AWAITING_INPUT, TaskState.STOPPED}),
    TaskState.PAUSED: frozenset({TaskState.RUNNING, TaskState.STOPPED}),
    TaskState.AWAITING_INPUT: frozenset({TaskState.RUNNING, TaskState.STOPPED}),
    TaskState.INTERRUPTED: frozenset({TaskState.PLANNING, TaskState.RUNNING, TaskState.AWAITING_INPUT, TaskState.FAILED, TaskState.STOPPED}),
    TaskState.SUCCEEDED: frozenset(),
    TaskState.FAILED: frozenset(),
    TaskState.STOPPED: frozenset(),
}

PROFILE_BY_CATEGORY: dict[str, str] = {
    "browser-automation": "browser_use",
    "web-search": "browser_use",
    "file-management": "terminal_use",
    "download-management": "terminal_use",
    "terminal-control": "terminal_use",
    "memory-management": "memory_use",
}


def profile_for_category(category: str) -> str:
    return PROFILE_BY_CATEGORY.get(category, "computer_use")


def _now_iso() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


@dataclass
class PlanStep:
    id: str
    description: str
    profile: str
    tool: str
    args: dict[str, Any] = field(default_factory=dict)
    depends_on: list[str] = field(default_factory=list)
    status: str = "pending"  # pending | running | succeeded | failed | skipped
    result: dict[str, Any] | None = None
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "description": self.description,
            "profile": self.profile,
            "tool": self.tool,
            "args": self.args,
            "depends_on": list(self.depends_on),
            "status": self.status,
            "result": self.result,
            "error": self.error,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "PlanStep":
        return cls(
            id=str(raw["id"]),
            description=str(raw.get("description") or ""),
            profile=str(raw.get("profile") or "computer_use"),
            tool=str(raw["tool"]),
            args=dict(raw.get("args") or {}),
            depends_on=list(raw.get("depends_on") or []),
            status=str(raw.get("status") or "pending"),
            result=raw.get("result"),
            error=str(raw.get("error") or ""),
        )


def validate_plan(steps: list[PlanStep], registry: ToolRegistry) -> list[str]:
    """Validate plan DAG: unique ids, registered tools, valid deps, no cycles."""
    errors: list[str] = []
    if not steps:
        return ["plan has no steps"]
    seen_ids: dict[str, PlanStep] = {}
    for st in steps:
        if st.id in seen_ids:
            errors.append(f"duplicate step id: {st.id!r}")
        seen_ids[st.id] = st
        if not registry.has(st.tool):
            errors.append(f"step {st.id!r} references unknown tool: {st.tool!r}")

    for st in steps:
        for dep in st.depends_on:
            if dep == st.id:
                errors.append(f"step {st.id!r} depends on itself")
            elif dep not in seen_ids:
                errors.append(f"step {st.id!r} depends on unknown step: {dep!r}")

    # Cycle detection via DFS coloring (0=unvisited, 1=visiting, 2=done)
    color: dict[str, int] = {sid: 0 for sid in seen_ids}

    def dfs(sid: str) -> bool:
        color[sid] = 1
        for dep in seen_ids[sid].depends_on:
            if dep not in seen_ids:
                continue
            if color[dep] == 1:
                return True
            if color[dep] == 0 and dfs(dep):
                return True
        color[sid] = 2
        return False

    for sid in seen_ids:
        if color[sid] == 0 and dfs(sid):
            errors.append(f"dependency cycle detected involving step {sid!r}")
            break
    return errors


def repair_args(args: dict[str, Any]) -> dict[str, Any]:
    """Safely normalize minor argument formatting issues before execution."""
    repaired: dict[str, Any] = {}
    for k, v in (args or {}).items():
        if isinstance(v, str):
            stripped = v.strip()
            if k in ("level", "step", "limit", "timeout") and stripped.isdigit():
                repaired[k] = int(stripped)
            elif k in ("muted", "confirmed") and stripped.lower() in ("true", "false"):
                repaired[k] = stripped.lower() == "true"
            else:
                repaired[k] = stripped
        else:
            repaired[k] = v
    return repaired


def assess_task(steps: list[PlanStep]) -> tuple[bool, str]:
    """NOCA-style assessor: task succeeds only when every step succeeded."""
    if not steps:
        return False, "no steps to assess"
    failed = [s for s in steps if s.status != "succeeded"]
    if failed:
        first = failed[0]
        return False, f"step {first.id} ({first.tool}) is {first.status}: {first.error or 'incomplete'}"
    return True, f"all {len(steps)} step(s) verified succeeded"


class NOCAStore:
    """Local SQLite store for NOCA tasks, plans, step progress, and event log."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path if db_path is not None else NOCA_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    instruction TEXT NOT NULL,
                    state TEXT NOT NULL,
                    plan_json TEXT NOT NULL,
                    summary TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    detail_json TEXT NOT NULL,
                    ts TEXT NOT NULL
                );
                """
            )

    def create_task(self, task_id: str, instruction: str, steps: list[PlanStep]) -> dict[str, Any]:
        now = _now_iso()
        plan_json = json.dumps([s.to_dict() for s in steps])
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO tasks (id, instruction, state, plan_json, summary, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (task_id, instruction, TaskState.PLANNING.value, plan_json, "", now, now),
            )
            conn.execute(
                "INSERT INTO events (task_id, event_type, detail_json, ts) VALUES (?, ?, ?, ?)",
                (task_id, "task_created", json.dumps({"instruction": instruction, "steps": len(steps)}), now),
            )
        return self.get_task(task_id) or {}

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            return None
        return {
            "id": row["id"],
            "instruction": row["instruction"],
            "state": row["state"],
            "steps": [PlanStep.from_dict(s) for s in json.loads(row["plan_json"])],
            "summary": row["summary"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_tasks(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, instruction, state, summary, created_at, updated_at FROM tasks ORDER BY updated_at DESC LIMIT ?",
                (max(1, min(limit, 100)),),
            ).fetchall()
        return [dict(r) for r in rows]

    def transition(self, task_id: str, target: TaskState, *, summary: str | None = None, detail: dict[str, Any] | None = None) -> TaskState:
        with self._connect() as conn:
            row = conn.execute("SELECT state FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise KeyError(f"unknown task: {task_id}")
            current = TaskState(row["state"])
            if target != current and target not in ALLOWED_TRANSITIONS[current]:
                raise ValueError(f"invalid state transition: {current.value} -> {target.value}")
            now = _now_iso()
            if summary is None:
                conn.execute("UPDATE tasks SET state = ?, updated_at = ? WHERE id = ?", (target.value, now, task_id))
            else:
                conn.execute("UPDATE tasks SET state = ?, summary = ?, updated_at = ? WHERE id = ?", (target.value, summary, now, task_id))
            conn.execute(
                "INSERT INTO events (task_id, event_type, detail_json, ts) VALUES (?, ?, ?, ?)",
                (task_id, f"state_{target.value}", json.dumps(detail or {}), now),
            )
        return target

    def save_plan(self, task_id: str, steps: list[PlanStep]) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE tasks SET plan_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps([s.to_dict() for s in steps]), _now_iso(), task_id),
            )

    def log_event(self, task_id: str, event_type: str, detail: dict[str, Any] | None = None) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO events (task_id, event_type, detail_json, ts) VALUES (?, ?, ?, ?)",
                (task_id, event_type, json.dumps(detail or {}), _now_iso()),
            )

    def get_events(self, task_id: str, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT seq, task_id, event_type, detail_json, ts FROM events WHERE task_id = ? ORDER BY seq ASC LIMIT ?",
                (task_id, max(1, min(limit, 500))),
            ).fetchall()
        return [
            {
                "seq": r["seq"],
                "task_id": r["task_id"],
                "event_type": r["event_type"],
                "detail": json.loads(r["detail_json"]),
                "ts": r["ts"],
            }
            for r in rows
        ]


class NOCAOrchestrator:
    """Executes validated multi-step command DAGs with checkpointed resume & assessment."""

    def __init__(self, registry: ToolRegistry, store: NOCAStore | None = None) -> None:
        self.registry = registry
        self.store = store or NOCAStore()

    async def run(
        self,
        instruction: str,
        steps: list[PlanStep],
        *,
        task_id: str | None = None,
        confirmed: bool = False,
    ) -> dict[str, Any]:
        tid = task_id or f"noca-{uuid.uuid4().hex[:8]}"
        self.store.create_task(tid, instruction, steps)
        errors = validate_plan(steps, self.registry)
        if errors:
            msg = "; ".join(errors)
            self.store.log_event(tid, "plan_rejected", {"errors": errors})
            self.store.transition(tid, TaskState.FAILED, summary=msg, detail={"errors": errors})
            return self.status(tid)
        self.store.log_event(tid, "plan_validated", {"steps": [s.id for s in steps]})
        self.store.transition(tid, TaskState.RUNNING)
        return await self._execute_pending(tid, confirmed=confirmed)

    async def resume(self, task_id: str, *, confirmed: bool = False) -> dict[str, Any]:
        task = self.store.get_task(task_id)
        if task is None:
            raise KeyError(f"unknown task: {task_id}")
        current = TaskState(task["state"])
        if current in FINAL_STATES and current != TaskState.FAILED:
            raise ValueError(f"cannot resume task in final state: {current.value}")
        if current == TaskState.FAILED:
            # Allow resuming a failed task from the first non-succeeded step.
            with self.store._connect() as conn:
                conn.execute(
                    "UPDATE tasks SET state = ?, updated_at = ? WHERE id = ?",
                    (TaskState.INTERRUPTED.value, _now_iso(), task_id),
                )
        self.store.log_event(task_id, "task_resumed", {"from_state": current.value})
        self.store.transition(task_id, TaskState.RUNNING)
        return await self._execute_pending(task_id, confirmed=confirmed)

    def pause(self, task_id: str) -> dict[str, Any]:
        self.store.transition(task_id, TaskState.PAUSED, summary="paused by user")
        return self.status(task_id)

    def stop(self, task_id: str) -> dict[str, Any]:
        self.store.transition(task_id, TaskState.STOPPED, summary="stopped by user")
        return self.status(task_id)

    def status(self, task_id: str) -> dict[str, Any]:
        task = self.store.get_task(task_id)
        if task is None:
            raise KeyError(f"unknown task: {task_id}")
        return {
            "id": task["id"],
            "instruction": task["instruction"],
            "state": task["state"],
            "summary": task["summary"],
            "steps": [s.to_dict() for s in task["steps"]],
            "created_at": task["created_at"],
            "updated_at": task["updated_at"],
        }

    def events(self, task_id: str, limit: int = 100) -> list[dict[str, Any]]:
        return self.store.get_events(task_id, limit=limit)

    def list_tasks(self, limit: int = 20) -> list[dict[str, Any]]:
        return self.store.list_tasks(limit=limit)

    async def _execute_pending(self, task_id: str, *, confirmed: bool = False) -> dict[str, Any]:
        task = self.store.get_task(task_id)
        assert task is not None
        steps: list[PlanStep] = task["steps"]
        by_id = {s.id: s for s in steps}

        while True:
            # Honor external pause/stop before scheduling the next step.
            live_state = TaskState(self.store.get_task(task_id)["state"])
            if live_state != TaskState.RUNNING:
                return self.status(task_id)

            # Pick the next pending/failed step whose dependencies have all succeeded.
            nxt = next(
                (
                    s
                    for s in steps
                    if s.status != "succeeded"
                    and all(by_id[dep].status == "succeeded" for dep in s.depends_on if dep in by_id)
                ),
                None,
            )
            if nxt is None:
                break

            repaired = repair_args(nxt.args)
            nxt.args = repaired
            nxt.status = "running"
            nxt.error = ""
            self.store.save_plan(task_id, steps)
            self.store.log_event(task_id, "step_started", {"step_id": nxt.id, "tool": nxt.tool, "profile": nxt.profile})

            t0 = time.perf_counter()
            res: ToolResult = await self.registry.invoke(nxt.tool, confirmed=confirmed, **repaired)
            elapsed = round((time.perf_counter() - t0) * 1000, 1)

            if res.ok:
                nxt.status = "succeeded"
                nxt.result = res.to_dict()
                self.store.save_plan(task_id, steps)
                self.store.log_event(task_id, "step_succeeded", {"step_id": nxt.id, "tool": nxt.tool, "elapsed_ms": elapsed})
                continue

            if res.needs_confirm:
                nxt.status = "pending"
                nxt.error = res.error
                self.store.save_plan(task_id, steps)
                self.store.log_event(task_id, "step_needs_confirm", {"step_id": nxt.id, "tool": nxt.tool, "error": res.error})
                self.store.transition(task_id, TaskState.AWAITING_INPUT, summary=f"awaiting confirmation for {nxt.tool}")
                return self.status(task_id)

            nxt.status = "failed"
            nxt.error = res.error
            nxt.result = res.to_dict()
            self.store.save_plan(task_id, steps)
            self.store.log_event(task_id, "step_failed", {"step_id": nxt.id, "tool": nxt.tool, "error": res.error})
            self.store.transition(task_id, TaskState.FAILED, summary=f"stopped at {nxt.id} ({nxt.tool}): {res.error}")
            return self.status(task_id)

        ok, summary = assess_task(steps)
        self.store.log_event(task_id, "task_assessed", {"ok": ok, "summary": summary})
        self.store.transition(task_id, TaskState.SUCCEEDED if ok else TaskState.FAILED, summary=summary)
        return self.status(task_id)


def register_noca_tools(reg: ToolRegistry, orchestrator: NOCAOrchestrator | None = None) -> NOCAOrchestrator:
    """Register NOCA task inspection & control tools in the unified ToolRegistry."""
    orch = orchestrator or NOCAOrchestrator(reg)
    reg.register("noca.status", "Inspect saved NOCA task state and step progress.", "task-planning", orch.status, retries=1)
    reg.register("noca.events", "Read the ordered event log for a NOCA task.", "task-planning", orch.events, retries=1)
    reg.register("noca.list", "List recent local NOCA tasks.", "task-planning", orch.list_tasks, retries=1)
    reg.register("noca.pause", "Pause a running NOCA task cleanly.", "task-planning", orch.pause, retries=0)
    reg.register("noca.stop", "Stop a NOCA task permanently.", "task-planning", orch.stop, retries=0)
    return orch
