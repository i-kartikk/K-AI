---
name: window-management
description: List, minimize, restore, and maximize macOS windows.
tools: [window.list, window.set_state, app.open]
keywords: [window, minimize, maximize, restore, full screen, tile, arrange]
---

# Window Management

## When to Activate
Activate when managing window visibility, size, or titles.

## Required Tools
`window.list`, `window.set_state`, `app.open`

## Execution Instructions
1. Call window.list to confirm target window exists.
2. Apply window.set_state (minimize, restore, or maximize).

## Error Handling
If no window is found, focus the app first via app.open and retry.

## Verification
Re-run window.list or check screen state to confirm the change.

## Safety Restrictions
Never close windows holding unsaved documents without confirmation.
