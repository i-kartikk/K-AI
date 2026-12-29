"""Tests for persistent cross-session user memory (Live off/on & app restarts)."""

from __future__ import annotations

import asyncio
from pathlib import Path

from freefall import memory
from freefall.brain.prompt import build_context
from freefall.live.agent import TOOLS, LiveAgent
from freefall.skills import AutonomousAgent, build_default_registry
from freefall.types import Frame


def test_extract_remember_and_recall_phrases():
    assert memory.extract_remember_text("Remember that my car is parked on B2") == "my car is parked on B2"
    assert memory.extract_remember_text("Hey Kartik's AI, remember my gate code is 4812.") == "my gate code is 4812"
    assert memory.extract_remember_text("Please don't forget that Sarah's birthday is March 10") == "Sarah's birthday is March 10"
    assert memory.extract_remember_text("What did I tell you to remember about my car?") is None
    assert memory.extract_remember_text("Do you remember my gate code?") is None

    assert memory.extract_recall_query("What did I tell you to remember about parking?") == "parking"
    assert memory.extract_recall_query("What do you remember about gate code?") == "gate code"
    assert memory.extract_recall_query("Recall Sarah") == "Sarah"
    assert memory.extract_recall_query("Show my memories") == ""
    assert memory.extract_recall_query("Open Safari") is None


def test_save_recall_dedup_forget_and_persist_across_restarts(tmp_path: Path):
    store = tmp_path / "user_memories.json"

    m1 = memory.save_memory("Remember that my car is parked on floor B2", source="live", path=store)
    assert m1["text"] == "my car is parked on floor B2"
    assert "car" in m1["keywords"] and "parked" in m1["keywords"]

    # Case-insensitive duplicate updates instead of creating a second entry.
    m1_dup = memory.save_memory("My car is parked on floor b2", source="live", path=store)
    assert m1_dup["id"] == m1["id"]
    assert len(memory.list_memories(path=store)) == 1

    memory.save_memory("dentist appointment is Friday at 4pm", source="task", path=store)

    # Fresh read from disk (simulates closing and reopening Kartik's AI).
    hits = memory.recall_memories("park", path=store)
    assert len(hits) == 1 and "B2" in hits[0]["text"]

    hits2 = memory.recall_memories("dentist Friday", path=store)
    assert len(hits2) == 1 and "4pm" in hits2[0]["text"]

    # Empty query returns all recent memories newest first.
    recent = memory.recall_memories("", path=store)
    assert len(recent) == 2 and "dentist" in recent[0]["text"]

    # File permissions are private (0600).
    mode = store.stat().st_mode & 0o777
    assert mode == 0o600

    # Forget by id.
    res = memory.forget_memory(m1["id"], path=store)
    assert res["removed"] == 1
    assert memory.recall_memories("car", path=store) == []


def test_super_wake_word_recognized_everywhere():
    from freefall.audio.media import is_wake_phrase
    from freefall.decide.addressed import WAKE_WORDS
    from freefall.instant import match as instant_match

    assert "super" in WAKE_WORDS
    assert is_wake_phrase("Super")
    assert is_wake_phrase("Hey Super, open Safari")
    assert memory.extract_remember_text("Super, remember my locker is 9921") == "my locker is 9921"
    assert memory.extract_recall_query("Super, what did I tell you to remember about locker?") == "locker"
    intent = instant_match("Super, open Safari")
    assert intent is not None and intent.kind == "open" and "safari" in repr(intent).lower()


def test_live_tool_memory_and_registry_integration(tmp_path: Path, monkeypatch):
    store = tmp_path / "user_memories.json"
    monkeypatch.setattr(memory, "USER_MEMORIES_PATH", store)

    assert any(t.name == "memory" for t in TOOLS)

    reg = build_default_registry()
    for name in ("memory.save", "memory.recall", "memory.list", "memory.forget"):
        assert reg.has(name), f"missing {name}"

    agent_live = LiveAgent.__new__(LiveAgent)

    async def run():
        saved = await agent_live.tool_memory(op="save", text="laptop locker pin is 9921")
        assert saved["ok"] and saved["saved"]["id"] == 1

        recalled = await agent_live.tool_memory(op="recall", text="locker")
        assert recalled["ok"] and recalled["count"] == 1
        assert "9921" in recalled["memories"][0]["text"]

        # AutonomousAgent works with Live mode off using the exact same store.
        auto = AutonomousAgent(reg)
        rep = await auto.execute("What did I tell you to remember about locker?")
        assert rep.ok and rep.intent == "memory_recall"
        assert "9921" in rep.steps[0].result.data[0]["text"]

        # build_context injects matching memories for non-Live planner turns.
        ctx = build_context(
            task="check my laptop locker",
            turn=1,
            max_turns=3,
            frame=Frame(jpeg=b"", width=100, height=100, t=0.0),
            held="none",
            confirmed=[],
            feedback=[],
        )
        assert "Saved user memories" in ctx and "9921" in ctx

        forgot = await agent_live.tool_memory(op="forget", text="locker")
        assert forgot["ok"] and forgot["removed"] == 1

    asyncio.run(run())
