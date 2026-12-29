"""Tests for the NOCA-inspired orchestrator, DAG validator, SQLite store, and resume."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from freefall.skills import (
    NOCAOrchestrator,
    NOCAStore,
    PlanStep,
    TaskState,
    ToolRegistry,
    build_default_registry,
)
from freefall.skills.noca_orchestrator import repair_args, validate_plan


def test_validate_plan_rejects_unknown_tools_missing_deps_and_cycles():
    reg = ToolRegistry()
    reg.register("a.run", "a", "computer_use", lambda: "ok")
    reg.register("b.run", "b", "browser_use", lambda: "ok")

    assert any("unknown tool" in e for e in validate_plan([PlanStep("s1", "bad", "computer_use", "no.such")], reg))
    assert any("unknown step" in e for e in validate_plan([PlanStep("s1", "bad dep", "computer_use", "a.run", depends_on=["missing"])], reg))

    cyclic = [
        PlanStep("s1", "one", "computer_use", "a.run", depends_on=["s2"]),
        PlanStep("s2", "two", "browser_use", "b.run", depends_on=["s1"]),
    ]
    assert any("cycle" in e for e in validate_plan(cyclic, reg))


def test_repair_args_normalizes_numbers_and_booleans():
    assert repair_args({"level": " 45 ", "muted": "false", "query": "  hello  "}) == {
        "level": 45,
        "muted": False,
        "query": "hello",
    }


def test_noca_orchestrator_runs_resumes_without_duplicating_and_persists(tmp_path: Path):
    db = tmp_path / "noca_tasks.sqlite"
    reg = ToolRegistry()
    calls: list[str] = []
    fail_second = {"on": True}

    def step_one(name: str):
        calls.append(f"one:{name}")
        return {"ok": True, "name": name}

    def step_two():
        calls.append("two")
        if fail_second["on"]:
            raise RuntimeError("transient interruption")
        return {"verified": True}

    reg.register("app.open", "open", "app-control", step_one, retries=0)
    reg.register("app.check", "check", "app-control", step_two, retries=0)

    async def run():
        orch = NOCAOrchestrator(reg, NOCAStore(db))
        steps = [
            PlanStep("s1", "Open Notes", "computer_use", "app.open", {"name": "Notes"}),
            PlanStep("s2", "Verify Notes", "computer_use", "app.check", {}, depends_on=["s1"]),
        ]
        first = await orch.run("open and verify Notes", steps, task_id="task-1")
        assert first["state"] == TaskState.FAILED.value
        assert calls == ["one:Notes", "two"]

        # Simulate app close & reopen with a brand-new orchestrator reading the same SQLite DB.
        fail_second["on"] = False
        orch2 = NOCAOrchestrator(reg, NOCAStore(db))
        resumed = await orch2.resume("task-1")
        assert resumed["state"] == TaskState.SUCCEEDED.value
        # Step 1 MUST NOT have re-run!
        assert calls == ["one:Notes", "two", "two"]

        event_types = [e["event_type"] for e in orch2.events("task-1")]
        assert "task_created" in event_types
        assert "plan_validated" in event_types
        assert "step_succeeded" in event_types
        assert "step_failed" in event_types
        assert "task_resumed" in event_types
        assert "task_assessed" in event_types

        # Stopped/succeeded tasks cannot be resumed.
        with pytest.raises(ValueError):
            await orch2.resume("task-1")

    asyncio.run(run())


def test_default_registry_exposes_noca_tools():
    reg = build_default_registry()
    for name in ("noca.status", "noca.events", "noca.list", "noca.pause", "noca.stop"):
        assert reg.has(name), f"missing {name}"
