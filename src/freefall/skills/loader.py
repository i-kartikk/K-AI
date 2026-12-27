"""Dynamic loader for `.agent/skills/*/SKILL.md` files in standard Agent Skills format."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.DOTALL)


@dataclass(frozen=True)
class SkillSpec:
    name: str
    description: str
    path: Path
    tools: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()
    body: str = ""
    sections: dict[str, str] = field(default_factory=dict)


def _parse_frontmatter(raw: str) -> tuple[dict[str, str], str]:
    m = _FRONTMATTER_RE.match(raw)
    if not m:
        return {}, raw
    meta: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ":" not in line:
            continue
        k, _, v = line.partition(":")
        meta[k.strip().lower()] = v.strip().strip("\"'")
    return meta, m.group(2).strip()


def _parse_sections(body: str) -> dict[str, str]:
    sections: dict[str, str] = {}
    current = "overview"
    buf: list[str] = []
    for line in body.splitlines():
        if line.startswith("## "):
            if buf:
                sections[current] = "\n".join(buf).strip()
            current = line[3:].strip().lower()
            buf = []
        else:
            buf.append(line)
    if buf:
        sections[current] = "\n".join(buf).strip()
    return sections


def _parse_csv(value: str) -> tuple[str, ...]:
    cleaned = value.strip().strip("[]")
    if not cleaned:
        return ()
    return tuple(item.strip().strip("\"'") for item in cleaned.split(",") if item.strip())


class SkillLoader:
    """Dynamically discovers and matches reusable Agent Skills from `.agent/skills`."""

    def __init__(self, skills_dir: str | Path | None = None) -> None:
        if skills_dir is None:
            skills_dir = Path(__file__).resolve().parents[3] / ".agent" / "skills"
        self.skills_dir = Path(skills_dir)
        self._skills: dict[str, SkillSpec] = {}
        self.reload()

    def reload(self) -> dict[str, SkillSpec]:
        found: dict[str, SkillSpec] = {}
        if self.skills_dir.is_dir():
            for md in sorted(self.skills_dir.glob("*/SKILL.md")):
                raw = md.read_text(encoding="utf-8")
                meta, body = _parse_frontmatter(raw)
                name = meta.get("name") or md.parent.name
                spec = SkillSpec(
                    name=name,
                    description=meta.get("description", ""),
                    path=md,
                    tools=_parse_csv(meta.get("tools", "")),
                    keywords=_parse_csv(meta.get("keywords", "")),
                    body=body,
                    sections=_parse_sections(body),
                )
                found[name] = spec
        self._skills = found
        return found

    def all(self) -> list[SkillSpec]:
        return list(self._skills.values())

    def get(self, name: str) -> SkillSpec | None:
        return self._skills.get(name)

    def match(self, instruction: str) -> SkillSpec | None:
        """Select the best matching skill for a natural-language instruction."""
        low = (instruction or "").lower()
        if not low:
            return None
        best: tuple[int, SkillSpec] | None = None
        for spec in self._skills.values():
            score = sum(2 for kw in spec.keywords if kw.lower() in low)
            if spec.name.replace("-", " ") in low:
                score += 3
            if score > 0 and (best is None or score > best[0]):
                best = (score, spec)
        return best[1] if best else self._skills.get("computer-use")
