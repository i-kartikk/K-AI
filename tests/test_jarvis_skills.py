"""Unit and integration tests for Kartik's AI Jarvis-style skills, registry, and agent loop."""

from __future__ import annotations

import asyncio
from pathlib import Path

from freefall.skills import AutonomousAgent, SkillLoader, ToolRegistry, build_default_registry, redact_secrets
from freefall.skills.browser_tools import build_search_url

EXPECTED_SKILLS = {
    "computer-use",
    "browser-automation",
    "web-search",
    "app-control",
    "window-management",
    "file-management",
    "terminal-control",
    "screen-understanding",
    "voice-assistant",
    "task-planning",
    "memory-management",
    "email-management",
    "calendar-management",
    "download-management",
    "application-testing",
    "security-guard",
    "bilingual-voice-and-precision",
}


def test_all_16_skills_discoverable_and_backed_by_real_tools():
    loader = SkillLoader()
    reg = build_default_registry()
    found = {s.name for s in loader.all()}
    assert found == EXPECTED_SKILLS
    for spec in loader.all():
        assert spec.description, f"{spec.name} missing description"
        assert spec.tools, f"{spec.name} missing tools"
        for tool in spec.tools:
            assert reg.has(tool), f"skill {spec.name} references missing tool {tool!r}"
        for sec in ("when to activate", "required tools", "execution instructions", "error handling", "verification", "safety restrictions"):
            assert sec in spec.sections, f"{spec.name} missing section {sec!r}"


def test_skill_loader_matches_natural_language_intents():
    loader = SkillLoader()
    assert loader.match("search Google for Python async").name == "web-search"
    assert loader.match("close the chrome tab").name == "browser-automation"
    assert loader.match("draft an email in Mail").name == "email-management"
    assert loader.match("pause the video in background").name == "voice-assistant"
    assert loader.match("list recent downloads").name == "download-management"


def test_registry_retries_timeouts_logging_and_redaction():
    async def run():
        reg = ToolRegistry()
        calls = {"n": 0}

        def flaky():
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("transient sk-1234567890abcdefghijklmnop error")
            return "recovered"

        async def slow():
            await asyncio.sleep(0.3)
            return "late"

        reg.register("test.flaky", "flaky op", "test", flaky, retries=1)
        reg.register("test.slow", "slow op", "test", slow, timeout_s=0.05, retries=0)
        reg.register("test.risky", "risky op", "test", lambda: "done", requires_confirm=True)

        ok = await reg.invoke("test.flaky")
        assert ok.ok and ok.data == "recovered" and ok.attempts == 2

        timed_out = await reg.invoke("test.slow")
        assert not timed_out.ok and "timeout" in timed_out.error

        blocked = await reg.invoke("test.risky")
        assert not blocked.ok and blocked.needs_confirm
        allowed = await reg.invoke("test.risky", confirmed=True)
        assert allowed.ok and allowed.data == "done"

        assert "[REDACTED]" in redact_secrets("key=sk-1234567890abcdefghijklmnop")
        assert len(reg.logs) == 4

    asyncio.run(run())


def test_terminal_blocks_destructive_and_file_ops_work(tmp_path: Path):
    async def run():
        reg = build_default_registry()
        target = tmp_path / "hello.txt"
        moved = tmp_path / "renamed.txt"

        c = await reg.invoke("file.create", path=str(target), content="Kartik's AI")
        assert c.ok and target.exists()
        r = await reg.invoke("file.read", path=str(target))
        assert r.ok and r.data == "Kartik's AI"
        m = await reg.invoke("file.move", src=str(target), dst=str(moved))
        assert m.ok and moved.exists() and not target.exists()

        # Delete requires confirmation
        d_block = await reg.invoke("file.delete", path=str(moved))
        assert not d_block.ok and d_block.needs_confirm
        d_ok = await reg.invoke("file.delete", path=str(moved), confirmed=True)
        assert d_ok.ok and not moved.exists()

        # Destructive shell command blocked even when confirmed
        bad = await reg.invoke("terminal.run", command="rm -rf /", confirmed=True)
        assert not bad.ok and "destructive" in bad.error.lower()

        safe = await reg.invoke("terminal.run", command="echo jarvis-ok", confirmed=True)
        assert safe.ok and "jarvis-ok" in safe.data["stdout"]

    asyncio.run(run())


def test_search_url_builder_and_autonomous_agent_loop():
    assert "youtube.com/results?search_query=lo-fi+music" in build_search_url("lo-fi music", "youtube")


def test_lock_screen_supported_with_confirmation_gate():
    from freefall.safety.system_items import request_names

    assert request_names("Can you lock my screen?", "lock")
    assert request_names("lock my mac", "lock")

    reg = build_default_registry()
    assert reg.has("system.lock_screen")
    tool = reg.get("system.lock_screen")
    assert tool is not None and tool.requires_confirm and tool.retries == 0

    agent = AutonomousAgent(reg)
    intent, _, steps = agent.plan("Can you lock my screen?")
    assert intent == "system_control" and len(steps) == 1 and steps[0].tool == "system.lock_screen"

    async def run():
        res = await agent.execute("Can you lock my screen?")
        assert not res.ok and res.steps[0].result is not None and res.steps[0].result.needs_confirm

    asyncio.run(run())


def test_system_time_and_prompt_use_mac_local_time():
    import datetime as dt
    from freefall.brain.prompt import build_context
    from freefall.skills.system_awareness import system_time
    from freefall.types import Frame

    info = system_time()
    now = dt.datetime.now().astimezone()
    assert info["date"] == now.strftime("%Y-%m-%d")
    assert info["timezone"]
    assert "UTC" in info["formatted"]

    reg = build_default_registry()
    assert reg.has("system.time")

    ctx = build_context(
        task="make an event today",
        turn=1,
        max_turns=5,
        frame=Frame(jpeg=b"", width=100, height=100, t=0.0),
        held="none",
        confirmed=[],
        feedback=[],
    )
    assert "Local Mac time:" in ctx and now.strftime("%Y-%m-%d") in ctx


def test_registry_defaults_to_no_blind_retries():
    async def run():
        reg = ToolRegistry()
        calls = {"n": 0}

        def side_effect():
            calls["n"] += 1
            raise RuntimeError("boom after side effect")

        reg.register("test.event", "create event", "test", side_effect)
        res = await reg.invoke("test.event")
        assert not res.ok and res.attempts == 1 and calls["n"] == 1

    asyncio.run(run())


def test_agent_loop_resumes_from_interrupted_step_without_duplicating():
    async def run():
        reg = ToolRegistry()
        calls: list[str] = []
        fail_second = {"on": True}

        def open_app(name: str):
            calls.append(f"open:{name}")
            return {"opened": name}

        def list_apps():
            calls.append("list")
            if fail_second["on"]:
                raise RuntimeError("temporary interruption")
            return ["Notes"]

        reg.register("app.open", "open app", "app-control", open_app)
        reg.register("app.list", "list apps", "app-control", list_apps)

        agent = AutonomousAgent(reg)
        first = await agent.execute("open Notes")
        assert not first.ok
        assert calls == ["open:Notes", "list"]
        assert agent.pending_checkpoint("open Notes") == 1

        # Resume should continue from step 2 (app.list) and NOT re-run app.open.
        fail_second["on"] = False
        second = await agent.execute("open Notes")
        assert second.ok
        assert calls == ["open:Notes", "list", "list"]
        assert "resumed from step 2" in second.summary
        assert agent.pending_checkpoint("open Notes") is None

    asyncio.run(run())


def test_live_tool_act_dedups_and_resumes_within_turn():
    from contextlib import contextmanager
    import time
    from freefall.live.agent import LiveAgent

    class _Clock:
        def now(self) -> float:
            return time.monotonic()

    class _Ring:
        def newest(self):
            return None

    class _FakeSession:
        def __init__(self):
            self.clock = _Clock()
            self.ring = _Ring()
            self.live_act = None

        @contextmanager
        def live_turn(self):
            yield True

    async def run():
        s = _FakeSession()
        agent = LiveAgent.__new__(LiveAgent)
        agent.s = s
        agent.refs = {}
        agent.act_lock = asyncio.Lock()
        agent.denials = 0
        agent.last_act_t = None
        agent.closed = False
        seen: list[str] = []
        fail_once = {"on": True}

        async def live_act(lines):
            seen.append(lines[0])
            if lines[0] == "press enter" and fail_once["on"]:
                fail_once["on"] = False
                return [f"{lines[0]} (error: transient)"]
            return [f"{lines[0]} (ok)"]

        s.live_act = live_act

        # First run: type succeeds, press enter fails; duplicate type in batch is dropped.
        r1 = await agent.tool_act(['type "hello"', 'type "hello"', "press enter"])
        assert not r1["ok"]
        assert seen == ['type "hello"', "press enter"]

        # Retry same batch in same turn: skips 'type "hello"', resumes at 'press enter'.
        r2 = await agent.tool_act(['type "hello"', "press enter"])
        assert r2["ok"] and r2.get("resumed_skipped") == 1
        assert seen == ['type "hello"', "press enter", "press enter"]

        # Calling again in the same turn does nothing.
        r3 = await agent.tool_act(['type "hello"', "press enter"])
        assert r3["ok"] and r3.get("deduped") is True
        assert seen == ['type "hello"', "press enter", "press enter"]

    asyncio.run(run())
    assert "github.com/search?q=freefall" in build_search_url("freefall", "github")
    assert "google.com/search?q=python" in build_search_url("python", "google")

    async def run():
        reg = ToolRegistry()
        reg.register("browser.search", "mock search", "web-search", lambda query, engine: {"url": build_search_url(query, engine)})
        reg.register("browser.read_dom", "mock dom", "browser-automation", lambda browser: {"dom": "title: Results"})
        agent = AutonomousAgent(reg)
        report = await agent.execute("search Google for Kartik's AI")
        assert report.ok
        assert report.skill == "web-search"
        assert len(report.steps) == 2
        assert all(s.verified for s in report.steps)

    asyncio.run(run())


def test_system_awareness_duplicates_latest_and_checkpoints(tmp_path: Path):
    async def run():
        reg = build_default_registry()
        # Verify all checklist integration tools are registered (including Slack!)
        for name in (
            "system.battery", "system.disk", "system.network", "system.displays",
            "files.find_duplicates", "files.latest",
            "notes.create", "notes.search", "spotify.status", "spotify.control",
            "vscode.open_project", "slack.open", "whatsapp.open_chat",
            "calendar.tomorrow", "browser.check_captcha",
            "task.save_checkpoint", "task.resume_checkpoint",
        ):
            assert reg.has(name), f"missing tool: {name}"

        # Duplicate PDF detection
        (tmp_path / "a.pdf").write_bytes(b"same-content-123")
        (tmp_path / "b.pdf").write_bytes(b"same-content-123")
        (tmp_path / "resume_v2.pdf").write_bytes(b"latest-resume")
        dups = await reg.invoke("files.find_duplicates", folder=str(tmp_path), extension="pdf")
        assert dups.ok and len(dups.data) == 1 and len(dups.data[0]["files"]) == 2

        latest = await reg.invoke("files.latest", query="resume", folder=str(tmp_path))
        assert latest.ok and latest.data[0]["name"] == "resume_v2.pdf"

        # Stateful task checkpoint save & resume
        ckpt = str(tmp_path / "checkpoints.json")
        s = await reg.invoke(
            "task.save_checkpoint",
            task_id="t1",
            instruction="research AI",
            completed_steps=["open chrome"],
            next_step="search google",
            path=ckpt,
        )
        assert s.ok
        r = await reg.invoke("task.resume_checkpoint", task_id="t1", path=ckpt)
        assert r.ok and r.data["found"] and r.data["next_step"] == "search google"

    asyncio.run(run())
