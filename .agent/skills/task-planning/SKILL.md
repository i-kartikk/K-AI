---
name: task-planning
description: Decompose complex requests into verified multi-step tool executions.
tools: [app.list, window.list, browser.list_tabs]
keywords: [plan, multi-step, workflow, automate, steps, organize]
---

# Task Planning

## When to Activate
Activate for multi-step or cross-app workflows.

## Required Tools
`app.list`, `window.list`, `browser.list_tabs`

## Execution Instructions
1. Break the request into minimal ordered steps.
2. Assign the best matching skill to each step.
3. Verify each step before advancing.

## Error Handling
Stop on unrecoverable errors and report the exact failing step and recovery options.

## Verification
Verify the final application state satisfies every part of the user request.

## Safety Restrictions
Pause for confirmation before any irreversible or external-sending step.
