# Kartik's AI (K' AI)

A macOS voice-and-screen autonomous desktop assistant built on [Freefall](https://github.com/walidboulanouar/freefall), customized with **Jarvis-style agent skills**, native macOS/browser automation tools, automatic offline fallback, and a custom **Cyber Aurora** UI & app branding.

- **Latest Release (macOS 14+):** [Download `Kartiks-AI-macOS.zip` (v0.3.1)](https://github.com/i-kartikk/K-AI/releases/download/v0.3.1/Kartiks-AI-macOS.zip)
- **License:** [MIT](LICENSE)

---

## Features

- **Voice & Screen Control:** Talk or type commands using the native Swift macOS app (`ScreenCaptureKit`, Accessibility API, `CGEvent`, push-to-talk, live voice, and on-device speech-to-text).
- **Autonomous Agent & Jarvis Skills:** Dynamically loads 16 `.agent/skills/*/SKILL.md` skills wired to real Python tools via `src/freefall/skills/`.
- **Native macOS Tools (`macos_tools.py`):** Control apps, manage windows, browse/search files (Finder & Spotlight `mdfind`), compose Mail drafts, read Calendar events, manage clipboard/volume, capture screenshots, and run guarded shell commands (`terminal.run` with confirmation, timeout, and secret redaction).
- **Multi-Browser DOM Automation (`browser_tools.py`, `capture/browser_dom.py`):** Open URLs, search the web, manage tabs, inspect live HTML/DOM, and auto-pause media across Chromium browsers and Safari.
- **Persistent Learning (`src/freefall/learning.py`):** Stores lessons and mistake-learning notes locally in `~/.freefall/lessons.json`.
- **Automatic Offline Fallback (`src/freefall/offline.py`):** Seamlessly falls back to a local Ollama model when offline or when a cloud provider is unavailable.
- **MCP Integration (`src/freefall/mcp/`):** Exposes registered tools and skills alongside the core MCP server.
- **Safety First:** Built-in confirmation gates, destructive shell command blocking, secret redaction, and an instant emergency stop.

---

## Architecture

```text
User (Voice / Live / Push-to-Talk / Drive / Background / Guide / MCP)
        │
        ▼
  AutonomousAgent (src/freefall/skills/agent_loop.py)
  ├─ SkillLoader (.agent/skills/*/SKILL.md — 16 skills)
  ├─ LessonStore (~/.freefall/lessons.json)
  ├─ OfflineFallbackProvider (src/freefall/offline.py — local Ollama fallback)
  └─ ToolRegistry (src/freefall/skills/registry.py)
       ├─ macos_tools.py       (apps, windows, files, Spotlight, clipboard, volume, Mail, Calendar, Terminal)
       ├─ browser_tools.py     (multi-browser URLs, search, tabs, live HTML/DOM, media pause)
       ├─ pav_engine.py        (perception-action-verification navigation)
       ├─ element_detector.py  (UI element detection)
       ├─ system_awareness.py  (active app/system context)
       ├─ app_integrations.py  (app-specific helpers)
       └─ freefall.mcp         (exposes skills & tools via MCP)
```

For full design notes and integration decisions, see [docs/JARVIS_INTEGRATION_PLAN.md](docs/JARVIS_INTEGRATION_PLAN.md).

---

## Agent Skills (`.agent/skills/`)

| Category | Skills |
| --- | --- |
| **Desktop & Apps** | `app-control`, `window-management`, `computer-use`, `screen-understanding`, `application-testing` |
| **Files & Shell** | `file-management`, `download-management`, `terminal-control` |
| **Web & Comms** | `browser-automation`, `web-search`, `email-management`, `calendar-management` |
| **Assistant Core** | `voice-assistant`, `task-planning`, `memory-management`, `security-guard` |

---

## Download & Install (macOS)

1. Download **`Kartiks-AI-macOS.zip`** from the [Releases page](https://github.com/i-kartikk/K-AI/releases/tag/v0.3.1).
2. Unzip it and move the app into `/Applications`.
3. Grant the required macOS permissions in **System Settings → Privacy & Security**:
   - **Screen Recording**
   - **Accessibility**
   - **Microphone**
   - **Input Monitoring**
4. *(Optional)* For live browser DOM reading and media auto-pause, enable:
   - **Chrome / Chromium:** `View → Developer → Allow JavaScript from Apple Events`
   - **Safari:** `Develop → Allow JavaScript from Apple Events`
5. *(Optional)* Keep **Ollama** running locally for automatic offline AI fallback.

> **Emergency Stop:** Press **`Esc` twice** or click **Stop** at any time to immediately halt agent actions.

---

## Local Development

### Prerequisites

- macOS 14+ (Apple Silicon recommended)
- Python 3.11+ (3.12 or 3.13 recommended for optional on-device `local-stt`)
- Xcode Command Line Tools / Swift (to build the macOS app)

### Setup

```sh
git clone https://github.com/i-kartikk/K-AI.git
cd K-AI
cp .env.example .env
make venv
```

### Build & Run the macOS App

```sh
make app        # build the native macOS app bundle
make open       # launch the app
make doctor     # run environment & permission checks
```

### Run Tests

```sh
# Jarvis skills & tool registry tests
.venv/bin/python -m pytest -p no:cacheprovider tests/test_jarvis_skills.py

# PAV navigation tests
.venv/bin/python -m pytest -p no:cacheprovider tests/test_pav_navigation.py

# Full Python & Swift test suites
make test
```

---

## Credits & License

Built on top of the open-source [Freefall](https://github.com/walidboulanouar/freefall) project and licensed under the [MIT License](LICENSE).
