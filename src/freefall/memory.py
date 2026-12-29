"""Persistent cross-session user memory for Kartik's AI.

Stores explicit facts and notes the user asks Kartik's AI to remember in
`~/.freefall/user_memories.json` (0600, atomic writes) so they survive:
  - turning Live mode off and back on
  - closing and reopening the app
  - switching between Live mode, Drive, Background, and Skills/MCP

Note: kept separate from `~/.freefall/memory.json` (which the Swift app uses
for its own recent task list and preferences).
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

USER_MEMORIES_PATH = Path.home() / ".freefall" / "user_memories.json"

_STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "ask", "asked", "at", "be", "but", "by",
        "can", "could", "did", "do", "does", "for", "from", "have", "hey", "i",
        "in", "is", "it", "its", "just", "keep", "kartik", "kartiks", "ai",
        "freefall", "super", "me", "mind", "my", "no", "not", "note", "of", "on", "or",
        "please", "recall", "remember", "saved", "say", "said", "show", "some",
        "something", "tell", "told", "that", "the", "this", "to", "was", "were",
        "what", "where", "when", "which", "who", "with", "would", "you", "your",
        "about", "all", "memories", "memory", "things", "thing",
    }
)

_REMEMBER_RE = re.compile(
    r"^(?:(?:hey|hi|ok|okay)\s+)?(?:super|kartik(?:'s)?\s+ai|k[\s'-]*ai|freefall)[,:\s]+"
    r"(?:please\s+)?"
    r"(?:remember(?:\s+this|\s+that)?|don'?t\s+forget(?:\s+that)?|keep\s+in\s+mind(?:\s+that)?|memorize(?:\s+that)?)"
    r"[\s:,-]+(.+?)[.!\s]*$"
    r"|^(?:please\s+)?(?:remember(?:\s+this|\s+that)?|don'?t\s+forget(?:\s+that)?|keep\s+in\s+mind(?:\s+that)?|memorize(?:\s+that)?)"
    r"[\s:,-]+(.+?)[.!\s]*$",
    re.IGNORECASE,
)

_RECALL_RE = re.compile(
    r"^(?:(?:(?:hey|hi|ok|okay)\s+)?(?:super|kartik(?:'s)?\s+ai|k[\s'-]*ai|freefall)[,:\s]+)?"
    r"(?:please\s+)?"
    r"(?:"
    r"what\s+(?:did\s+i\s+(?:tell|ask)\s+you\s+to\s+remember|do\s+you\s+remember|did\s+you\s+remember|have\s+you\s+remembered)(?:\s+(?:about|for|regarding)\s+(.+?))?"
    r"|do\s+you\s+remember(?:\s+(?:anything\s+about|about|what|where|when|who|my|the))?\s*(.+?)"
    r"|recall(?:\s+(?:about|my|the))?\s*(.*)"
    r"|(?:show|list|get)\s+(?:my\s+|all\s+)?(?:saved\s+)?memories(?:\s+(?:about|for)\s+(.+?))?"
    r")[?!.\s]*$",
    re.IGNORECASE,
)

_QUESTION_START_RE = re.compile(r"^(?:what|where|when|who|why|how|do|did|does|can|could|is|are)\b", re.IGNORECASE)


def _store_path(path: Path | None = None) -> Path:
    return path if path is not None else USER_MEMORIES_PATH


def _now_iso() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def extract_keywords(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
    out: list[str] = []
    seen: set[str] = set()
    for tok in tokens:
        if len(tok) < 2 and not tok.isdigit():
            continue
        if tok in _STOPWORDS or tok in seen:
            continue
        seen.add(tok)
        out.append(tok)
    return out


def _load(path: Path | None = None) -> dict[str, Any]:
    target = _store_path(path)
    if not target.exists():
        return {"version": 1, "items": []}
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            return data
    except Exception:
        pass
    return {"version": 1, "items": []}


def _save_atomic(data: dict[str, Any], path: Path | None = None) -> None:
    target = _store_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, indent=2, ensure_ascii=False)
    fd, tmp_name = tempfile.mkstemp(prefix=".user_memories_", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
        os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def extract_remember_text(utterance: str) -> str | None:
    """Extract the fact to remember from a natural-language request, or None."""
    text = (utterance or "").strip()
    if not text or text.endswith("?") or _QUESTION_START_RE.match(text):
        return None
    m = _REMEMBER_RE.match(text)
    if not m:
        return None
    raw_fact = next((g for g in m.groups() if g is not None), "")
    fact = raw_fact.strip().strip("\"'")
    if len(fact) < 2:
        return None
    return fact


def extract_recall_query(utterance: str) -> str | None:
    """Extract recall keywords from a memory question, or None if not a recall."""
    text = (utterance or "").strip()
    if not text:
        return None
    m = _RECALL_RE.match(text)
    if not m:
        return None
    for grp in m.groups():
        if grp is not None and grp.strip():
            return grp.strip().strip("\"'?!")
    return ""


def save_memory(text: str, *, source: str = "user", path: Path | None = None) -> dict[str, Any]:
    """Persist a user memory to disk (deduplicated case-insensitively)."""
    clean = (text or "").strip()
    if not clean:
        raise ValueError("memory text cannot be empty")
    # Strip leading "remember that ..." if caller passed the whole phrase.
    extracted = extract_remember_text(clean)
    if extracted:
        clean = extracted
    data = _load(path)
    items: list[dict[str, Any]] = data["items"]
    norm = " ".join(clean.lower().split())
    now = _now_iso()
    for item in items:
        if " ".join(str(item.get("text", "")).lower().split()) == norm:
            item["updated_at"] = now
            item["keywords"] = extract_keywords(clean)
            _save_atomic(data, path)
            return dict(item)
    next_id = max((int(i.get("id", 0)) for i in items), default=0) + 1
    entry = {
        "id": next_id,
        "text": clean,
        "keywords": extract_keywords(clean),
        "created_at": now,
        "source": source,
    }
    items.append(entry)
    _save_atomic(data, path)
    return dict(entry)


def _match_score(query: str, q_tokens: list[str], item: dict[str, Any]) -> int:
    raw_text = str(item.get("text", "")).lower()
    if not raw_text:
        return 0
    score = 0
    q_low = " ".join(query.lower().split())
    if q_low and q_low in raw_text:
        score += 5
    item_tokens = set(item.get("keywords") or []) | set(extract_keywords(raw_text))
    for qt in q_tokens:
        if qt in item_tokens:
            score += 3
        elif any(it.startswith(qt) or qt.startswith(it) for it in item_tokens if len(it) >= 3 and len(qt) >= 3):
            score += 2
        elif qt in raw_text:
            score += 1
    return score


def recall_memories(query: str = "", *, limit: int = 8, path: Path | None = None) -> list[dict[str, Any]]:
    """Find saved memories matching keywords (or most recent if query is empty)."""
    items = list(_load(path).get("items") or [])
    if not items:
        return []
    q = (query or "").strip()
    if not q:
        return list(reversed(items))[: max(1, limit)]
    q_tokens = extract_keywords(q)
    if not q_tokens:
        q_tokens = [t for t in re.findall(r"[a-z0-9]+", q.lower()) if t]
    scored: list[tuple[int, int, dict[str, Any]]] = []
    for idx, item in enumerate(items):
        s = _match_score(q, q_tokens, item)
        if s > 0:
            scored.append((s, idx, item))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [dict(item) for _, _, item in scored[: max(1, limit)]]


def list_memories(*, limit: int = 50, path: Path | None = None) -> list[dict[str, Any]]:
    items = list(_load(path).get("items") or [])
    return [dict(i) for i in reversed(items)][: max(1, limit)]


def forget_memory(query_or_id: str | int, *, path: Path | None = None) -> dict[str, Any]:
    """Delete a saved memory by numeric id or matching keyword/text."""
    data = _load(path)
    items: list[dict[str, Any]] = data["items"]
    removed: list[dict[str, Any]] = []
    target_id: int | None = None
    if isinstance(query_or_id, int):
        target_id = query_or_id
    elif isinstance(query_or_id, str) and query_or_id.strip().isdigit():
        target_id = int(query_or_id.strip())

    kept: list[dict[str, Any]] = []
    if target_id is not None:
        for item in items:
            if int(item.get("id", -1)) == target_id:
                removed.append(item)
            else:
                kept.append(item)
    else:
        q = str(query_or_id or "").strip().lower()
        for item in items:
            if q and q in str(item.get("text", "")).lower():
                removed.append(item)
            else:
                kept.append(item)
    if removed:
        data["items"] = kept
        _save_atomic(data, path)
    return {"removed": len(removed), "items": removed}


def format_memories_for_prompt(query: str = "", *, limit: int = 12, path: Path | None = None) -> str:
    """Return concise bullet lines of saved user memories for system/turn prompts."""
    found = recall_memories(query, limit=limit, path=path) if query.strip() else list_memories(limit=limit, path=path)
    if not found:
        return ""
    return "\n".join(f"- [#{m.get('id')}] {m.get('text')}" for m in found)
