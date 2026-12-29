---
name: bilingual-voice-and-precision
description: Accurate hybrid clicking, English + Hindi/Hinglish voice commands, zero-LLM fast shortcuts, AgentScope-style SOP delegation, and self-training error recovery adapted from AgentScope, ZEHEN, and opensky.
tools: [hotkey.press, app.open, volume.up, volume.down, volume.mute, system.time, system.lock_screen, browser.search, browser.read_dom, memory.save, memory.recall]
keywords: [super, hindi, hinglish, kholo, awaaz, yaad rakho, precision click, sop, self-train]
---

# Bilingual Voice & Precision Clicking Skill

## When to Activate
Activate for any voice or text command in **English, Hindi, or Hinglish** (including after wake word **"Super"**), for precision UI clicking, or for multi-step commands needing AgentScope-style role handoff.

## Required Tools
- `app.open`, `hotkey.press`, `system.time`, `system.lock_screen`
- `volume.up`, `volume.down`, `volume.mute`
- `browser.search`, `browser.read_dom`
- `memory.save`, `memory.recall`

## Execution Instructions
1. **Normalize bilingual input** (ZEHEN pattern): understand English, Hindi, and Hinglish seamlessly (e.g., `"Chrome kholo"` → `open "Chrome"`, `"awaaz badhao"` → `volume.up`, `"screen lock karo"` → `system.lock_screen`, `"yaad rakho ..."` → `memory.save`).
2. **Use the zero-LLM fast tier first** (opensky pattern): execute common single-step commands (open app, volume, mute, time, new/close tab, lock screen, memory save/recall) directly without unnecessary model round-trips.
3. **Accurate click hierarchy** (never guess raw coordinates first):
   - Tier 1: Accessibility element ID (`press #N` / `type #N`)
   - Tier 2: AX selector / exact semantic role + label match
   - Tier 3: Live webpage DOM/HTML coordinates (never confuse browser address bar with in-page search)
   - Tier 4: OCR text box center
   - Tier 5: Pixel coordinates only as a last resort
4. **SOP role handoff** (AgentScope pattern): execute multi-step tasks through `planner → grounder → executor → verifier`, delegating long cross-app jobs cleanly and keeping voice + text on shared local memory.
5. **Self-training loop**: whenever a click, shortcut, or command fails, save a concise lesson to `~/.freefall/lessons.json` and switch strategy instead of repeating the failed action.

## Error Handling
- Never retry a side-effect action blindly (`retries=0`).
- If a step stops midway, resume from the exact unfinished step using saved NOCA/agent checkpoints.
- Never repeat the same failed click twice—escalate to the next detection tier or a keyboard shortcut.

## Verification
- Confirm focus/state change on the next fresh screen frame or AX/DOM read before declaring a step complete.
- Read saved memory back directly when answering `"what did I tell you to remember ..."` questions.

## Safety Restrictions
- Keep all saved memories and lessons strictly local on this Mac (`~/.freefall/`, never pushed to GitHub).
- Never bypass CAPTCHAs or anti-bot challenges; ask the user to complete them directly.
- Never run destructive shell commands without blocking/confirmation.
