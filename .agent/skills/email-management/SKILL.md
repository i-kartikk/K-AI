---
name: email-management
description: Compose Mail.app email drafts safely without auto-sending.
tools: [mail.draft, app.open]
keywords: [email, mail, draft, reply, compose, inbox]
---

# Email Management

## When to Activate
Activate when drafting or preparing emails in Apple Mail.

## Required Tools
`mail.draft`, `app.open`

## Execution Instructions
1. Always create a visible draft using mail.draft.
2. Double-check recipient, subject, and body with the user.

## Error Handling
If Mail.app is not configured, open the webmail client via browser.open_url.

## Verification
Verify Mail.app opened with the drafted recipient and subject.

## Safety Restrictions
Never send emails automatically without explicit user confirmation.
