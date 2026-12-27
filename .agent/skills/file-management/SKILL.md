---
name: file-management
description: Create, read, search, move, rename, and delete local macOS files.
tools: [file.search, file.create, file.read, file.move, file.delete]
keywords: [file, folder, rename, move, delete, finder, spotlight, find file]
---

# File Management

## When to Activate
Activate for local file operations, Spotlight searches, and Finder organization.

## Required Tools
`file.search`, `file.create`, `file.read`, `file.move`, `file.delete`

## Execution Instructions
1. Locate files first with file.search.
2. Use file.read/file.create/file.move for safe edits.
3. Request confirmation before file.delete.

## Error Handling
If a path is missing, re-run file.search to locate the exact path.

## Verification
Confirm the file exists at the destination (or is removed after deletion).

## Safety Restrictions
file.delete always requires explicit user confirmation; never expose secrets in files.
