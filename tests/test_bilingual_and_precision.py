"""Tests for AgentScope SOP roles, ZEHEN bilingual commands, and opensky fast tier."""

from __future__ import annotations

from freefall.skills import AutonomousAgent, SkillLoader, build_default_registry
from freefall.skills.bilingual import normalize_bilingual_command, sop_pipeline_roles


def test_hinglish_and_hindi_normalization():
    assert normalize_bilingual_command("Super, Chrome kholo") == "open Chrome"
    assert normalize_bilingual_command("awaaz badhao") == "volume up"
    assert normalize_bilingual_command("awaaz kam karo") == "volume down"
    assert normalize_bilingual_command("screen lock karo") == "lock my screen"
    assert normalize_bilingual_command("kitne baje hain") == "what time is it"
    assert normalize_bilingual_command("yaad rakho my locker is 9921") == "remember my locker is 9921"
    assert "remember about locker" in normalize_bilingual_command("kya yaad rakha tha locker")
    assert normalize_bilingual_command("YouTube pe lo-fi music search karo") == "search YouTube for lo-fi music"
    assert normalize_bilingual_command("स्क्रीन लॉक करो") == "lock my screen"


def test_autonomous_agent_plans_bilingual_commands_locally():
    agent = AutonomousAgent(build_default_registry())
    intent, _, steps = agent.plan("Super, Chrome kholo")
    assert intent == "app_launch" and steps[0].tool == "app.open" and steps[0].args["name"] == "Chrome"

    intent, _, steps = agent.plan("awaaz badhao")
    assert intent == "volume" and steps[0].tool == "volume.up"

    intent, _, steps = agent.plan("screen lock karo")
    assert intent == "system_control" and steps[0].tool == "system.lock_screen"

    intent, _, steps = agent.plan("yaad rakho parking is B2")
    assert intent == "memory_save" and steps[0].tool == "memory.save"


def test_sop_roles_and_skill_discovered():
    assert sop_pipeline_roles("volume") == ("planner", "executor")
    assert sop_pipeline_roles("web_search") == ("planner", "executor", "verifier")
    assert sop_pipeline_roles("general") == ("planner", "grounder", "executor", "verifier")

    names = {s.name for s in SkillLoader().all()}
    assert "bilingual-voice-and-precision" in names
