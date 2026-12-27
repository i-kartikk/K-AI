---
name: download-management
description: Inspect and organize recent files in ~/Downloads.
tools: [downloads.list, file.move, file.search]
keywords: [download, downloads, recent file, organizer, installer]
---

# Download Management

## When to Activate
Activate when locating, reviewing, or organizing downloaded files.

## Required Tools
`downloads.list`, `file.move`, `file.search`

## Execution Instructions
1. Call downloads.list to inspect the newest files.
2. Use file.move only when the user asks to organize files.

## Error Handling
If ~/Downloads is missing or empty, report cleanly.

## Verification
Verify moved files exist at their new location.

## Safety Restrictions
Never automatically execute downloaded installers or scripts.
