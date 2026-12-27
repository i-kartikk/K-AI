---
name: security-guard
description: Enforce confirmations, secret redaction, permissions, and emergency stop.
tools: [terminal.run, file.delete, app.quit]
keywords: [security, safety, permission, password, secret, credential, stop]
---

# Security Guard

## When to Activate
Activate whenever an action involves risk, credentials, deletion, or destructive commands.

## Required Tools
`terminal.run`, `file.delete`, `app.quit`

## Execution Instructions
1. Require explicit confirmation for sends, deletes, purchases, quits, and shell commands.
2. Redact API keys and Bearer tokens from all logs.

## Error Handling
Fail closed whenever safety status is uncertain.

## Verification
Confirm requires_confirm=True is enforced when confirmed=False.

## Safety Restrictions
Never bypass macOS privacy controls, authentication, or CAPTCHAs; preserve Esc x2 emergency stop.
