---
name: memory-management
description: Persistent mistake-learning rules and per-app preferences.
tools: [file.read, file.create]
keywords: [memory, remember, lesson, learn, mistake, preference, history]
---

# Memory Management

## When to Activate
Activate when saving/reading learned rules (~/.freefall/lessons.json) or user preferences.

## Required Tools
`file.read`, `file.create`

## Execution Instructions
1. Load core skills and app-specific lessons before acting.
2. Record failures automatically so mistakes are not repeated.

## Error Handling
If lessons.json is unreadable, fall back safely to CORE_SKILLS.

## Verification
Confirm JSON parses cleanly after updates.

## Safety Restrictions
Never store API keys, tokens, or passwords in memory or lessons.
