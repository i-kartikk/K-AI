---
name: screen-understanding
description: Capture screenshots and inspect visual/AX/DOM screen state.
tools: [screen.capture, browser.read_dom, window.list]
keywords: [screenshot, capture, look at screen, ocr, see, inspect, read screen]
---

# Screen Understanding

## When to Activate
Activate when inspecting the current display, verifying outcomes, or reading on-screen content.

## Required Tools
`screen.capture`, `browser.read_dom`, `window.list`

## Execution Instructions
1. Use screen.capture for full-display snapshots.
2. Combine with AX element tables and browser.read_dom for exact labels and coordinates.

## Error Handling
If capture fails, verify macOS Screen Recording permission in System Settings.

## Verification
Verify output file exists and byte size > 0.

## Safety Restrictions
Never log or upload screenshots containing passwords, keys, or private payment details.
