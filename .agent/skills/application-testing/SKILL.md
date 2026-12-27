---
name: application-testing
description: Verify UI state, run smoke checks, and confirm action outcomes.
tools: [screen.capture, window.list, browser.read_dom, app.list]
keywords: [test, verify, check, smoke test, qa, debug]
---

# Application Testing

## When to Activate
Activate when validating that an app, page, or workflow works properly.

## Required Tools
`screen.capture`, `window.list`, `browser.read_dom`, `app.list`

## Execution Instructions
1. Capture baseline state (app.list/window.list/browser.read_dom).
2. Perform the action.
3. Capture post-action state and compare.

## Error Handling
On mismatch, record a lesson and report exact observed vs expected state.

## Verification
Both pre- and post-action checks succeed and match expectation.

## Safety Restrictions
Prefer dry-run or non-destructive checks when testing.
