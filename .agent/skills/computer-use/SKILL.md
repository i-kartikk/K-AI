---
name: computer-use
description: Screenshot capture, screen understanding, clicks, typing, scrolling, and AX-first control.
tools: [screen.capture, app.open, window.list]
keywords: [click, type, scroll, drag, desktop, screen, computer]
---

# Computer Use

## When to Activate
Activate when operating desktop apps via mouse, keyboard, or Accessibility elements.

## Required Tools
`screen.capture`, `app.open`, `window.list`

## Execution Instructions
1. Prefer AX element commands (press #N, type #N) over raw pixel coordinates.
2. Capture or inspect the screen before clicking.
3. Wait 150ms after clicking text fields before typing.

## Error Handling
If a click misses twice, switch strategy (AX #N -> DOM coords -> keyboard shortcut -> zoom).

## Verification
Confirm the target app and element state changed on the next frame or AX read.

## Safety Restrictions
Respect macOS Accessibility/Screen Recording permissions; keep Esc x2 kill switch active.
