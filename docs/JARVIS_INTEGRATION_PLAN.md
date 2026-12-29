# Kartik's AI — Jarvis Integration Plan & Architecture

This document records the research decision, architecture, and configuration for upgrading **Kartik's AI** (`freefall`) into a Jarvis-style autonomous macOS desktop assistant—**without** adding duplicate/overlapping desktop controllers.

## 1. GitHub Project Compatibility & Integration Decisions

| Project | License | macOS Support | Decision | Rationale |
| --- | --- | --- | --- | --- |
| **UI-TARS Desktop** (`bytedance/UI-TARS-desktop`) | Apache-2.0 | Yes (`arm64`/`x64` `.dmg`) | **Pattern adopted; not bundled** | Separate Electron desktop controller; bundling it would duplicate `Freefall.app` ScreenCaptureKit/AX/CGEvent control. |
| **Open Computer Use** (`opensymph/open-computer-use`) | Open-source | Partial | **Skipped** | Overlaps directly with Kartik's AI's existing native Swift executor and AX pipeline. |
| **Browser Use** (`browser-use/browser-use`) | MIT | Yes (Python 3.11+) | **DOM-first pattern integrated** | Reused Kartik's AI's zero-dependency `capture/browser_dom.py` + `skills/browser_tools.py` across 7 Chromium browsers and Safari (can optionally be added as a separate Playwright MCP server later if headless workflows are needed). |
| **macOS-MCP** (`CursorTouch/MacOS-MCP`) | MIT | Native macOS | **Native capabilities unified** | Implemented native macOS tools (Finder, Spotlight `mdfind`, Mail drafts, Calendar, clipboard, volume, windows, `screencapture`) directly inside `skills/macos_tools.py` and exposed via existing `freefall.mcp`. |
| **Desktop MCP** (`pocharlies-org/desktop-mcp`) | Open-source | Partial | **Skipped** | Avoids duplicate input injection alongside `Freefall.app` and `freefall.mcp`. |
| **Open Interpreter** (`OpenInterpreter/openinterpreter`) | Apache-2.0 | Yes | **Guarded shell tool integrated** | Exposed safe `terminal.run` inside `ToolRegistry` with `requires_confirm=True`, secret redaction, timeout enforcement, and `DESTRUCTIVE_SHELL_RE` blocking. |
| **Agent Skills Collection** (`sollexia/agent-skills`) | Open-source | Yes | **Standard adopted** | Implemented 16 dynamically discovered `.agent/skills/*/SKILL.md` skills wired 1:1 to real `ToolRegistry` tools via `skills/loader.py`. |
| **NVIDIA NOCA** (`NVIDIA/NOCA`) | Apache-2.0 | Linux/VM (patterns portable) | **Orchestrator patterns integrated natively** | Inherited NOCA's `TaskState` state machine, typed profiles (`computer_use`, `browser_use`, `terminal_use`, `memory_use`), DAG plan validator & cycle detector, safe argument repair, local SQLite task/event store (`~/.freefall/noca_tasks.sqlite`), pause/stop/resume-without-duplication, and strict assessor in `src/freefall/skills/noca_orchestrator.py` (no Go/OpenShell/Multipass VM overhead). |
| **AgentScope 2.0** (`agentscope-ai/agentscope`) | Apache-2.0 | Cross-platform | **SOP & TeamPipeline patterns integrated** | Adapted `planner → grounder → executor → verifier` SOP roles (`src/freefall/skills/bilingual.py`), shared voice/text local memory, and self-training lesson feedback loop (`~/.freefall/lessons.json`). |
| **ZEHEN** (`priyanshusta/ZEHEN`) | Open-source | Windows (voice patterns portable) | **Bilingual English + Hindi/Hinglish adapted** | Added Roman & Devanagari Hindi/Hinglish command normalization (`kholo`, `awaaz badhao`, `screen lock karo`, `yaad rakho`, `kitne baje hain`, `search karo`, etc.) in `src/freefall/skills/bilingual.py` and wired into `AutonomousAgent` + Live prompt. |
| **opensky** (`saadkamal/opensky`) | Open-source | macOS/Windows/Linux | **Fast local tier & precision clicks adapted** | Strengthened zero-LLM local fast-path command routing and 5-tier hybrid click hierarchy (`AX #N → selector → DOM → OCR → coords`) codified in `.agent/skills/bilingual-voice-and-precision/SKILL.md`. |

## 2. Unified Architecture

```text
User (Voice / Live / Push-to-Talk / Drive / Background / Guide / MCP)
        │
        ▼
  AutonomousAgent (src/freefall/skills/agent_loop.py)
  ├─ SkillLoader (.agent/skills/*/SKILL.md — 16 skills)
  ├─ LessonStore (~/.freefall/lessons.json — 8 OSWorld/CUA skills + mistake learning)
  ├─ OfflineFallbackProvider (src/freefall/offline.py — automatic Ollama fallback)
  └─ ToolRegistry (src/freefall/skills/registry.py)
       ├─ macos_tools.py   (apps, windows, files, Spotlight, clipboard, volume, Mail, Calendar, Terminal)
       ├─ browser_tools.py (multi-browser URLs, search, tabs, live HTML/DOM, media pause)
       └─ freefall.mcp     (exposes skills & registry tools alongside existing MCP tools)
```

## 3. Configuration & Permissions (macOS M2)

- **App**: `/Applications/Kartik's AI.app` (`arm64` native, Cyber Aurora theme, 3D robot icon).
- **Permissions** (System Settings → Privacy & Security): Screen Recording, Accessibility, Microphone, Input Monitoring.
- **Browser HTML/DOM & Auto-Pause**: Enable **View → Developer → Allow JavaScript from Apple Events** (Chrome/Chromium) or **Develop → Allow JavaScript from Apple Events** (Safari).
- **Offline AI**: Keep Ollama running locally (`qwen3.5:2b` auto-selected on this Mac M2).
- **Emergency Stop**: Press **`Esc` twice** or click **Stop** anytime.

## 4. Verification

```sh
.venv/bin/python -m pytest -p no:cacheprovider tests/test_jarvis_skills.py
```
