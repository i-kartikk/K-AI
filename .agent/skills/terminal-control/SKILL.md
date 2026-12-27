---
name: terminal-control
description: Execute safe macOS shell commands with secret redaction and destructive guards.
tools: [terminal.run]
keywords: [terminal, shell, command, cli, bash, zsh, script, run]
---

# Terminal Control

## When to Activate
Activate only when a task explicitly requires running a local shell command.

## Required Tools
`terminal.run`

## Execution Instructions
1. Prefer native tools over shell commands when possible.
2. Keep commands minimal, idempotent, and bounded by timeout.
3. Inspect stdout and returncode.

## Error Handling
On non-zero exit code, report stderr concisely without retrying destructive commands.

## Verification
Check returncode == 0 and verify expected stdout/file changes.

## Safety Restrictions
DESTRUCTIVE_SHELL_RE blocks destructive commands; terminal.run requires confirmation and redacts API keys.
