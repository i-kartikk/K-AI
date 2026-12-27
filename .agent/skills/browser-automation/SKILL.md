---
name: browser-automation
description: Multi-browser tab, URL, DOM/HTML reading, form filling, and workflow control across Chrome/Brave/Arc/Edge/Safari.
tools: [browser.open_url, browser.read_dom, browser.list_tabs, browser.new_tab, browser.close_tab]
keywords: [browser, chrome, safari, brave, arc, edge, tab, website, webpage, form, dom, html]
---

# Browser Automation

## When to Activate
Activate for navigating websites, managing tabs, reading webpage HTML/DOM, or filling web forms.

## Required Tools
`browser.open_url`, `browser.read_dom`, `browser.list_tabs`, `browser.new_tab`, `browser.close_tab`

## Execution Instructions
1. Use browser.open_url or browser.new_tab for URLs.
2. Use browser.read_dom to inspect interactive elements inside the webpage body.
3. Never click the browser address bar when typing inside a website (e.g., ChatGPT, YouTube).

## Error Handling
If DOM read returns empty (Apple Events JS disabled), fall back to AX elements and visual inspection.

## Verification
Check browser.list_tabs or browser.read_dom URL/title matches the target page.

## Safety Restrictions
Skip password inputs; never bypass logins, CAPTCHAs, or authentication dialogs.
