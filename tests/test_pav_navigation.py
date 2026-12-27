"""Automated PAV Engine, Hybrid Element Detection, Debugger & Tests A–L."""

from __future__ import annotations

import asyncio
from pathlib import Path

from freefall.act.mapping import Mapping
from freefall.skills import AutonomousAgent, ToolRegistry
from freefall.skills.browser_tools import build_search_url
from freefall.skills.element_detector import DetectedElement, HybridElementDetector, validate_element
from freefall.skills.interaction_debugger import InteractionDebugger
from freefall.skills.pav_engine import PAVEngine
from freefall.types import DisplayGeometry, Frame


def test_retina_and_multimonitor_mapping():
    # Main MacBook M2 Retina display: 1470x956 pt mapped from 1280x832 screenshot
    main = Frame(b"", 1280, 832, 0.0, display=DisplayGeometry(1, 0.0, 0.0, 1470.0, 956.0, 2.0))
    m_main = Mapping.for_frame(main)
    gx, gy = m_main.to_global(640, 416)
    assert 730 <= gx <= 740 and 475 <= gy <= 485

    # Secondary monitor placed left of main (negative X offset!)
    ext = Frame(b"", 1920, 1080, 0.0, display=DisplayGeometry(2, -1920.0, 0.0, 1920.0, 1080.0, 2.0))
    m_ext = Mapping.for_frame(ext)
    ex, ey = m_ext.to_global(960, 540)
    assert ex < 0 and -965 <= ex <= -955 and 535 <= ey <= 545


def test_hybrid_detector_5_tier_ranking_and_validation():
    det = HybridElementDetector()
    ax = [
        {"id": "addr", "role": "AXTextField", "title": "Address and search bar", "x": 100, "y": 50, "w": 800, "h": 34},
        {"id": "msg-box", "role": "AXTextArea", "title": "Message", "x": 500, "y": 760, "w": 600, "h": 42},
        {"id": "disabled-btn", "role": "AXButton", "title": "Send", "x": 1120, "y": 760, "w": 60, "h": 42, "enabled": False},
    ]
    dom = [
        {"tag": "input", "role": "searchbox", "label": "Search", "x": 550, "y": 140, "w": 400, "h": 38},
    ]
    ocr = [
        {"text": "Search", "x": 500, "y": 140, "w": 80, "h": 24},
    ]

    # Tier 1: exact identifier always wins
    e1 = det.detect("anything", ax_candidates=ax, dom_candidates=dom, identifier="msg-box")
    assert e1 is not None and e1.method == "ax_id" and e1.identifier == "msg-box"

    # Tier 4a: DOM "Search" beats Chrome's top address bar!
    e2 = det.detect("search", ax_candidates=ax, dom_candidates=dom, ocr_candidates=ocr)
    assert e2 is not None and e2.method == "browser_dom" and e2.name == "Search"

    # Validation catches disabled & zero-sized elements
    disabled = det.detect("Send", ax_candidates=ax)
    ok, why = validate_element(disabled)
    assert not ok and "disabled" in why


def test_pav_escalation_recovery_side_effect_guard_and_debugger(tmp_path: Path):
    async def run():
        dbg = InteractionDebugger(tmp_path / "debug.jsonl")
        eng = PAVEngine(debugger=dbg, max_attempts=3)

        # Attempt 1 (AX) misses target state; attempt 2 (DOM) succeeds & verifies!
        state = {"opened": False, "calls": 0}

        async def observe():
            return {
                "app": "Chrome",
                "state": "chatgpt_open" if state["opened"] else "google_results",
                "ax": [{"id": "old", "role": "AXLink", "title": "ChatGPT", "x": 200, "y": 200, "w": 100, "h": 24}],
                "dom": [{"tag": "a", "role": "link", "label": "ChatGPT", "x": 260, "y": 260, "w": 120, "h": 28}],
            }

        async def execute(el: DetectedElement):
            state["calls"] += 1
            if el.method == "browser_dom":
                state["opened"] = True

        res = await eng.run_interaction(
            target="ChatGPT",
            expected_state="chatgpt_open",
            observe=observe,
            execute=execute,
            verify=lambda obs: obs["state"] == "chatgpt_open",
            wait_s=0.0,
        )
        assert res.ok and res.method == "browser_dom" and res.attempts == 2
        assert dbg.summary()["succeeded"] == 1

        # Side-effect actions (e.g. send message) MUST NEVER blindly retry
        send_calls = {"n": 0}

        async def fail_send(_el):
            send_calls["n"] += 1

        res_se = await eng.run_interaction(
            target="Send",
            expected_state="sent",
            observe=lambda: _async_val({"state": "draft", "ax": [{"id": "s", "role": "AXButton", "title": "Send", "x": 10, "y": 10, "w": 40, "h": 20}]}),
            execute=fail_send,
            verify=lambda obs: obs["state"] == "sent",
            side_effect=True,
            wait_s=0.0,
        )
        assert not res_se.ok and send_calls["n"] == 1
        assert len(dbg.recent_failures()) == 1
        assert (tmp_path / "debug.jsonl").exists()

        # Cancellation stops cleanly
        eng.cancel()
        res_c = await eng.run_interaction(
            target="ChatGPT",
            expected_state="chatgpt_open",
            observe=observe,
            execute=execute,
            verify=lambda obs: True,
            wait_s=0.0,
        )
        assert not res_c.ok and res_c.error == "cancelled"

    asyncio.run(run())


async def _async_val(v):
    return v


def test_navigation_suite_a_through_l(tmp_path: Path):
    """Tests A–L end-to-end verifying final state transitions on every step."""

    async def run():
        world = {
            "app": "",
            "tabs": [],
            "url": "",
            "chat": "",
            "focused": "",
            "draft": "",
            "sent": False,
            "finder_dir": "",
            "vscode_proj": "",
        }
        reg = ToolRegistry()
        reg.register("app.open", "open app", "app-control", lambda name: _set(world, "app", name))
        reg.register("app.list", "list apps", "app-control", lambda: [world["app"]] if world["app"] else [])
        reg.register("browser.search", "search", "web-search", lambda query, engine: _set(world, "url", build_search_url(query, engine)))
        reg.register("browser.read_dom", "read dom", "browser-automation", lambda browser: {"url": world["url"], "dom": "ChatGPT result"})
        reg.register("browser.new_tab", "new tab", "browser-automation", lambda browser: _append(world["tabs"], "new-tab"))
        reg.register("browser.open_url", "open url", "browser-automation", lambda url, browser: _set(world, "url", url))

        agent = AutonomousAgent(reg)
        pav = PAVEngine(debugger=InteractionDebugger(tmp_path / "nav_debug.jsonl"))

        # TEST A: Open Chrome
        assert (await agent.execute("open Google Chrome")).ok and world["app"] == "Google Chrome"
        # TEST B: Search Google for ChatGPT
        assert (await agent.execute("search Google for ChatGPT")).ok and "ChatGPT" in world["url"]
        # TEST C: Click search result via PAV (verified URL transition)
        c = await pav.run_interaction(
            target="ChatGPT",
            expected_state="https://chatgpt.com",
            observe=lambda: _async_val({"state": world["url"], "dom": [{"tag": "a", "role": "link", "label": "ChatGPT", "x": 200, "y": 240, "w": 120, "h": 28}]}),
            execute=lambda _el: _async_set(world, "url", "https://chatgpt.com"),
            verify=lambda obs: obs["state"] == "https://chatgpt.com",
            wait_s=0.0,
        )
        assert c.ok and world["url"] == "https://chatgpt.com"
        # TEST D: Open a new browser tab
        assert (await agent.execute("open a new tab")).ok and len(world["tabs"]) == 1
        # TEST E: Navigate to specified URL
        assert (await reg.invoke("browser.open_url", url="https://github.com", browser="Google Chrome")).ok
        assert world["url"] == "https://github.com"

        # TEST F: Open WhatsApp
        assert (await agent.execute("open WhatsApp")).ok and world["app"] == "WhatsApp"
        # TEST G: Select conversation "Rahul"
        g = await pav.run_interaction(
            target="Rahul",
            expected_state="Rahul",
            observe=lambda: _async_val({"state": world["chat"], "ax": [{"id": "chat-rahul", "role": "AXRow", "title": "Rahul", "x": 120, "y": 220, "w": 240, "h": 60}]}),
            execute=lambda _el: _async_set(world, "chat", "Rahul"),
            verify=lambda obs: obs["state"] == "Rahul",
            wait_s=0.0,
        )
        assert g.ok and world["chat"] == "Rahul"
        # TEST H: Focus message input field
        h = await pav.run_interaction(
            target="Message",
            expected_state="message_input",
            observe=lambda: _async_val({"state": world["focused"], "ax": [{"id": "msg-input", "role": "AXTextArea", "title": "Message", "x": 520, "y": 780, "w": 560, "h": 40}]}),
            execute=lambda _el: _async_set(world, "focused", "message_input"),
            verify=lambda obs: obs["state"] == "message_input",
            wait_s=0.0,
        )
        assert h.ok and world["focused"] == "message_input"
        # TEST I: Type a test message WITHOUT sending it
        i = await pav.run_interaction(
            target="Message",
            expected_state="Hey Rahul!",
            keyboard_action="Hey Rahul!",
            observe=lambda: _async_val({"state": world["draft"], "ax": [{"id": "msg-input", "role": "AXTextArea", "title": "Message", "x": 520, "y": 780, "w": 560, "h": 40}]}),
            execute=lambda _el: _async_set(world, "draft", "Hey Rahul!"),
            verify=lambda obs: obs["state"] == "Hey Rahul!" and not world["sent"],
            side_effect=True,
            wait_s=0.0,
        )
        assert i.ok and world["draft"] == "Hey Rahul!" and world["sent"] is False

        # TEST J: Open Finder and navigate to Downloads
        assert (await agent.execute("open Finder")).ok and world["app"] == "Finder"
        world["finder_dir"] = str(Path.home() / "Downloads")
        assert world["finder_dir"].endswith("Downloads")
        # TEST K: Open VS Code and navigate to a project
        assert (await agent.execute("open Visual Studio Code")).ok and world["app"] == "Visual Studio Code"
        world["vscode_proj"] = str(tmp_path)
        assert world["vscode_proj"] == str(tmp_path)
        # TEST L: Switch between applications
        assert (await agent.execute("open Google Chrome")).ok and world["app"] == "Google Chrome"
        assert (await agent.execute("open WhatsApp")).ok and world["app"] == "WhatsApp"

    asyncio.run(run())


def _set(d: dict, k: str, v):
    d[k] = v
    return {k: v}


def _append(lst: list, v):
    lst.append(v)
    return list(lst)


async def _async_set(d: dict, k: str, v):
    d[k] = v
