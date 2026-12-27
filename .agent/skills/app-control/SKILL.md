---
name: app-control
description: Open, focus, list, and quit macOS applications cleanly.
tools: [app.open, app.quit, app.list]
keywords: [open app, launch, quit, switch app, whatsapp, notes, mail, finder]
---

# App Control

## When to Activate
Activate when launching, focusing, checking, or closing macOS apps.

## Required Tools
`app.open`, `app.quit`, `app.list`

## Execution Instructions
1. Use app.open with the app name or alias.
2. Do not re-open the same app twice in a row.
3. Wait briefly once for the window to appear.

## Error Handling
If open fails, check aliases (e.g., Antigravity -> Antigravity IDE, Chrome -> Google Chrome) or Spotlight.

## Verification
Call app.list to verify the app appears in running foreground applications.

## Safety Restrictions
Require confirmation before quitting apps with unsaved work (app.quit).
