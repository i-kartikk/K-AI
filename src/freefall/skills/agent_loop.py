"""10-step Autonomous Skill-Aware Agent Loop for Kartik's AI.

Workflow:
  1. Receive natural-language instruction
  2. Understand intent
  3. Break into executable steps
  4. Select matching skill from `.agent/skills`
  5. Discover and invoke registered tools
  6. Observe tool result
  7. Verify state outcome
  8. Recover from errors when possible
  9. Continue until complete
 10. Report outcome with execution log
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any

from .loader import SkillLoader, SkillSpec
from .registry import ToolRegistry, ToolResult


@dataclass
class AgentStep:
    index: int
    action: str
    tool: str
    args: dict[str, Any]
    result: ToolResult | None = None
    verified: bool = False
    recovery: str = ""


@dataclass
class AgentRunReport:
    instruction: str
    intent: str
    skill: str
    ok: bool
    summary: str
    steps: list[AgentStep] = field(default_factory=list)
    elapsed_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "instruction": self.instruction,
            "intent": self.intent,
            "skill": self.skill,
            "ok": self.ok,
            "summary": self.summary,
            "elapsed_ms": round(self.elapsed_ms, 1),
            "steps": [
                {
                    "index": s.index,
                    "action": s.action,
                    "tool": s.tool,
                    "args": s.args,
                    "verified": s.verified,
                    "recovery": s.recovery,
                    "result": s.result.to_dict() if s.result else None,
                }
                for s in self.steps
            ],
        }


class AutonomousAgent:
    """Skill-aware autonomous executor built on top of the unified ToolRegistry."""

    def __init__(self, registry: ToolRegistry, loader: SkillLoader | None = None) -> None:
        self.registry = registry
        self.loader = loader or SkillLoader()

    def plan(self, instruction: str) -> tuple[str, SkillSpec | None, list[AgentStep]]:
        text = instruction.strip()
        low = text.lower()
        skill = self.loader.match(text)
        steps: list[AgentStep] = []

        if m := re.search(r"search\s+(?:google\s+for|for|youtube\s+for|github\s+for)?\s*(.+)", text, re.I):
            engine = "youtube" if "youtube" in low else ("github" if "github" in low else "google")
            query = m.group(1).strip().strip("\"'")
            steps.append(AgentStep(1, f"Search {engine} for {query!r}", "browser.search", {"query": query, "engine": engine}))
            steps.append(AgentStep(2, "Inspect page DOM", "browser.read_dom", {"browser": "Google Chrome"}))
            return "web_search", skill, steps

        if "close" in low and "tab" in low:
            steps.append(AgentStep(1, "Close active tab", "browser.close_tab", {"browser": "Google Chrome"}))
            return "browser_tab", skill, steps

        if "new tab" in low:
            steps.append(AgentStep(1, "Open new browser tab", "browser.new_tab", {"browser": "Google Chrome"}))
            return "browser_tab", skill, steps

        if "pause" in low and any(w in low for w in ("video", "audio", "music", "media")):
            steps.append(AgentStep(1, "Pause background media", "media.pause_all", {}))
            return "media_control", skill, steps

        if "download" in low and any(w in low for w in ("list", "show", "recent", "find")):
            steps.append(AgentStep(1, "List recent Downloads", "downloads.list", {}))
            return "downloads", skill, steps

        if "volume" in low:
            if m := re.search(r"(\d{1,3})", low):
                steps.append(AgentStep(1, f"Set volume to {m.group(1)}%", "volume.set", {"level": int(m.group(1))}))
            else:
                steps.append(AgentStep(1, "Check current volume", "volume.get", {}))
            return "volume", skill, steps

        if m := re.fullmatch(r"(?:open|launch)\s+(.+)", text, re.I):
            app = m.group(1).strip().strip("\"'")
            steps.append(AgentStep(1, f"Open {app}", "app.open", {"name": app}))
            steps.append(AgentStep(2, "Verify running apps", "app.list", {}))
            return "app_launch", skill, steps

        if "clipboard" in low:
            steps.append(AgentStep(1, "Read clipboard", "clipboard.get", {}))
            return "clipboard", skill, steps

        if "calendar" in low or "events today" in low:
            steps.append(AgentStep(1, "List today's calendar events", "calendar.today", {}))
            return "calendar", skill, steps

        if "battery" in low:
            steps.append(AgentStep(1, "Check battery level", "system.battery", {}))
            return "system_awareness", skill, steps

        if "disk" in low or "storage" in low:
            steps.append(AgentStep(1, "Check disk usage", "system.disk", {}))
            return "system_awareness", skill, steps

        if "internet" in low or "online" in low or "offline" in low or "network" in low:
            steps.append(AgentStep(1, "Check network status", "system.network", {}))
            return "system_awareness", skill, steps

        if "monitor" in low or "display" in low:
            steps.append(AgentStep(1, "List connected displays", "system.displays", {}))
            return "system_awareness", skill, steps

        if "duplicate" in low:
            ext = "pdf" if "pdf" in low else ""
            steps.append(AgentStep(1, "Find duplicate files", "files.find_duplicates", {"extension": ext}))
            return "file_intelligence", skill, steps

        if "latest" in low and any(w in low for w in ("resume", "file", "pdf", "download")):
            q = "resume" if "resume" in low else ""
            steps.append(AgentStep(1, "Find latest matching file", "files.latest", {"query": q}))
            return "file_intelligence", skill, steps

        if "tomorrow" in low and any(w in low for w in ("schedule", "calendar", "event", "meeting")):
            steps.append(AgentStep(1, "List tomorrow's calendar events", "calendar.tomorrow", {}))
            return "calendar", skill, steps

        if "slack" in low:
            steps.append(AgentStep(1, "Open Slack", "slack.open", {}))
            return "app_launch", skill, steps

        if "spotify" in low:
            act = "play" if "play" in low else ("next" if "next" in low else ("previous" if "prev" in low else "pause"))
            steps.append(AgentStep(1, f"Spotify {act}", "spotify.control" if any(w in low for w in ("play", "pause", "next", "prev")) else "spotify.status", {"action": act} if any(w in low for w in ("play", "pause", "next", "prev")) else {}))
            return "media_control", skill, steps

        if "screenshot" in low:
            steps.append(AgentStep(1, "Capture screenshot", "screen.capture", {}))
            return "screenshot", skill, steps

        return "general", skill, steps

    async def execute(self, instruction: str, *, confirmed: bool = False) -> AgentRunReport:
        t0 = time.perf_counter()
        intent, skill, steps = self.plan(instruction)
        skill_name = skill.name if skill else "computer-use"
        if not steps:
            return AgentRunReport(
                instruction=instruction,
                intent=intent,
                skill=skill_name,
                ok=False,
                summary="No direct tool plan matched; delegate to the main Kartik's AI vision/AX planner.",
                elapsed_ms=(time.perf_counter() - t0) * 1000,
            )

        ok_all = True
        for step in steps:
            res = await self.registry.invoke(step.tool, confirmed=confirmed, **step.args)
            step.result = res
            if res.ok:
                step.verified = bool(res.data is not None)
                continue
            # Recovery attempt for transient failures on non-confirm actions.
            if not res.needs_confirm and step.tool == "browser.read_dom":
                step.recovery = "DOM read unavailable; continuing with browser navigation result."
                step.verified = False
                continue
            ok_all = False
            break

        summary = (
            f"Completed {len(steps)} step(s) using skill '{skill_name}'."
            if ok_all
            else f"Stopped at step {step.index} ({step.tool}): {step.result.error if step.result else 'failed'}"
        )
        return AgentRunReport(
            instruction=instruction,
            intent=intent,
            skill=skill_name,
            ok=ok_all,
            summary=summary,
            steps=steps,
            elapsed_ms=(time.perf_counter() - t0) * 1000,
        )
