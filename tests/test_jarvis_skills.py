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
