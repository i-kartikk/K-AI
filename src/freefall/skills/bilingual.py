"""Bilingual (English + Hindi/Hinglish) command normalization & SOP routing.

Adapts practical patterns from:
  - priyanshusta/ZEHEN: English + Hindi/Hinglish voice command support
  - saadkamal/opensky: zero-LLM local fast-path normalization for common actions
  - agentscope-ai/agentscope: lightweight SOP & TeamPipeline role assignment
    (planner -> grounder -> executor -> verifier)
"""

from __future__ import annotations

import re

# Hinglish / Hindi (Roman + Devanagari) -> canonical English command patterns.
_HINGLISH_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    # Memory save / recall
    (re.compile(r"^(?:yaad\s+rakh(?:o|na)?(?:\s+ki)?|याद\s+रख(?:ो|ना)(?:\s+कि)?)\s+(.+)$", re.I), r"remember \1"),
    (re.compile(r"^(?:kya\s+yaad\s+(?:rakha|hai)(?:\s+tha)?|क्या\s+याद\s+(?:रखा|है)(?:\s+था)?)(?:\s+(?:about|ke\s+baare\s+mein|के\s+बारे\s+में)?\s*(.*))?$", re.I), r"what did i tell you to remember about \1"),
    # Screen lock
    (re.compile(r"(?:\b(?:screen\s+lock\s+karo|lock\s+karo\s+screen|mac\s+lock\s+karo)\b|स्क्रीन\s+लॉक\s+करो)", re.I), "lock my screen"),
    # Volume & mute
    (re.compile(r"(?:\b(?:awaaz\s+badhao|volume\s+badhao|awaz\s+badhao)\b|आवाज़?\s+बढ़ाओ)", re.I), "volume up"),
    (re.compile(r"(?:\b(?:awaaz\s+kam\s+karo|volume\s+kam\s+karo|awaz\s+kam\s+karo)\b|आवाज़?\s+कम\s+करो)", re.I), "volume down"),
    (re.compile(r"(?:\b(?:mute\s+karo|awaaz\s+band\s+karo)\b|म्यूट\s+करो)", re.I), "mute"),
    (re.compile(r"(?:\bunmute\s+karo\b|अनम्यूट\s+करो)", re.I), "unmute"),
    # Time / date
    (re.compile(r"(?:\b(?:kitne\s+baje\s+hain?|kya\s+time\s+hua(?:\s+hai)?|samay\s+kya\s+hai)\b|कितने\s+बजे\s+हैं?)", re.I), "what time is it"),
    # Open app / site: "Chrome kholo", "YouTube kholo"
    (re.compile(r"^(.+?)\s+(?:kholo|open\s+karo|chalao|खोलो)$", re.I), r"open \1"),
    # Search: "Google pe X search karo", "YouTube pe X search karo"
    (re.compile(r"^(youtube|google|github)\s+(?:pe|par|पर)\s+(.+?)\s+(?:search\s+karo|dhundo|khojo|सर्च\s+करो|खोजो|chalao)$", re.I), r"search \1 for \2"),
    (re.compile(r"^(.+?)\s+(?:search\s+karo|dhundo|khojo|सर्च\s+करो|खोजो)$", re.I), r"search google for \1"),
    # Tabs / media / screenshot
    (re.compile(r"\b(?:tab\s+band\s+karo|टैब\s+बंद\s+करो)\b", re.I), "close tab"),
    (re.compile(r"\b(?:naya\s+tab\s+kholo|नया\s+टैब\s+खोलो)\b", re.I), "new tab"),
    (re.compile(r"\b(?:video\s+(?:roko|pause\s+karo)|gaana\s+roko|वीडियो\s+रोको|गाना\s+रोको)\b", re.I), "pause video"),
    (re.compile(r"\b(?:screenshot\s+lo|स्क्रीनशॉट\s+लो)\b", re.I), "take a screenshot"),
)

_WAKE_PREFIX_RE = re.compile(
    r"^(?:(?:hey|hi|ok|okay)\s+)?(?:super|zehen|opensky|kartik(?:'s)?\s+ai|k[\s'-]*ai|freefall)[,:\s]+",
    re.I,
)


def normalize_bilingual_command(text: str) -> str:
    """Normalize English, Hindi, or Hinglish voice commands to canonical English."""
    cleaned = _WAKE_PREFIX_RE.sub("", (text or "").strip()).strip()
    if not cleaned:
        return ""
    for pattern, repl in _HINGLISH_RULES:
        if pattern.search(cleaned):
            out = pattern.sub(repl, cleaned).strip()
            return re.sub(r"\s+", " ", out)
    return cleaned


def sop_pipeline_roles(intent: str) -> tuple[str, ...]:
    """Return AgentScope-style SOP role sequence for a given intent."""
    if intent in ("memory_save", "memory_recall", "volume", "system_awareness", "system_control"):
        return ("planner", "executor")
    if intent in ("web_search", "app_launch", "browser_tab", "media_control"):
        return ("planner", "executor", "verifier")
    return ("planner", "grounder", "executor", "verifier")
