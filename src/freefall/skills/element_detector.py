"""Hybrid UI Element Detector for Kartik's AI.

Ranking priority:
  1. Accessibility identifier (`ax_id`)
  2. Accessibility exact selector: role + title/label (`ax_selector`)
  3. Semantic text & role match (`semantic_ax`) — with browser address-bar guard
  4. Active webpage DOM/HTML / visual OCR candidate (`browser_dom` / `ocr`)
  5. Coordinate fallback (`coords`)
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from ..live.resolve import (
    BUTTON_ROLES,
    INTERACTIVE,
    TEXT_ROLES,
    _WANTS_ADDRESS_BAR,
    _is_browser_address_bar,
    score_candidate,
    words,
)

TIER_ORDER = ("ax_id", "ax_selector", "semantic_ax", "browser_dom", "ocr", "coords")


@dataclass(frozen=True)
class DetectedElement:
    name: str
    role: str
    label: str
    x: float
    y: float
    w: float
    h: float
    visible: bool = True
    enabled: bool = True
    clickable: bool = True
    confidence: float = 0.0
    identifier: str = ""
    method: str = "coords"
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def center(self) -> tuple[float, float]:
        return round(self.x + self.w / 2.0, 1), round(self.y + self.h / 2.0, 1)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "role": self.role,
            "label": self.label,
            "x": self.x,
            "y": self.y,
            "w": self.w,
            "h": self.h,
            "center": list(self.center),
            "visible": self.visible,
            "enabled": self.enabled,
            "clickable": self.clickable,
            "confidence": round(self.confidence, 3),
            "identifier": self.identifier,
            "method": self.method,
        }


def validate_element(el: DetectedElement | None) -> tuple[bool, str]:
    """Ensure a detected target is visible, enabled, sized, and interactable."""
    if el is None:
        return False, "element not found"
    if not el.visible:
        return False, f"{el.name or el.role} is not visible"
    if el.w <= 0 or el.h <= 0:
        return False, f"{el.name or el.role} has zero dimensions"
    if not el.enabled:
        return False, f"{el.name or el.role} is disabled"
    if not el.clickable:
        return False, f"{el.name or el.role} is not clickable/interactable"
    return True, "ok"


def _is_clickable_role(role: str) -> bool:
    return role in INTERACTIVE or role in TEXT_ROLES or role in BUTTON_ROLES or role.lower() in (
        "button", "link", "input", "textarea", "searchbox", "textbox", "row", "cell", "tab", "menuitem",
    )


def _from_ax(c: dict[str, Any], confidence: float, method: str) -> DetectedElement:
    name = str(c.get("title") or c.get("label") or c.get("placeholder") or c.get("id") or "")
    role = str(c.get("role") or "")
    label = str(c.get("label") or c.get("title") or c.get("placeholder") or c.get("value") or "")
    w = float(c.get("w", 0))
    h = float(c.get("h", 0))
    visible = bool(c.get("visible", True)) and w > 0 and h > 0
    enabled = bool(c.get("enabled", True))
    clickable = bool(c.get("clickable", _is_clickable_role(role)))
    return DetectedElement(
        name=name,
        role=role,
        label=label,
        x=float(c.get("x", 0)),
        y=float(c.get("y", 0)),
        w=w,
        h=h,
        visible=visible,
        enabled=enabled,
        clickable=clickable,
        confidence=confidence,
        identifier=str(c.get("id") or c.get("identifier") or ""),
        method=method,
    )


class HybridElementDetector:
    """5-tier hybrid detector prioritizing AX IDs/selectors over DOM/OCR/pixels."""

    def detect(
        self,
        target: str,
        *,
        ax_candidates: list[dict[str, Any]] = (),
        dom_candidates: list[dict[str, Any]] = (),
        ocr_candidates: list[dict[str, Any]] = (),
        identifier: str | None = None,
        role_hint: str | None = None,
        fallback_xy: tuple[float, float] | None = None,
        preferred_methods: tuple[str, ...] | None = None,
    ) -> DetectedElement | None:
        ranked = self.detect_all(
            target,
            ax_candidates=ax_candidates,
            dom_candidates=dom_candidates,
            ocr_candidates=ocr_candidates,
            identifier=identifier,
            role_hint=role_hint,
            fallback_xy=fallback_xy,
        )
        if preferred_methods:
            ranked = [el for el in ranked if el.method in preferred_methods]
        return ranked[0] if ranked else None

    def detect_all(
        self,
        target: str,
        *,
        ax_candidates: list[dict[str, Any]] = (),
        dom_candidates: list[dict[str, Any]] = (),
        ocr_candidates: list[dict[str, Any]] = (),
        identifier: str | None = None,
        role_hint: str | None = None,
        fallback_xy: tuple[float, float] | None = None,
    ) -> list[DetectedElement]:
        out: list[DetectedElement] = []
        target_low = (target or "").strip().casefold()
        target_toks = words(target or "")
        wants_addr = bool(_WANTS_ADDRESS_BAR.search(target or ""))
        roles = {role_hint} if role_hint else None

        # Tier 1: Exact Accessibility identifier
        if identifier:
            id_low = identifier.strip().casefold()
            for c in ax_candidates:
                cid = str(c.get("id") or c.get("identifier") or "").strip().casefold()
                if cid and cid == id_low:
                    out.append(_from_ax(c, 1.0, "ax_id"))

        # Tier 2: Exact Accessibility selector (role + exact title/label)
        for c in ax_candidates:
            title = str(c.get("title") or c.get("label") or c.get("placeholder") or "").strip().casefold()
            role = str(c.get("role") or "")
            if title and title == target_low and (not role_hint or role == role_hint):
                if not wants_addr and _is_browser_address_bar(c):
                    continue
                out.append(_from_ax(c, 0.95, "ax_selector"))

        # Tier 3: Semantic text & role matching across AX tree
        for c in ax_candidates:
            s = score_candidate(target_toks, roles, c)
            if not wants_addr and _is_browser_address_bar(c):
                s *= 0.35
            if s >= 0.45:
                out.append(_from_ax(c, min(0.90, s * 0.90), "semantic_ax"))

        # Tier 4a: Browser DOM/HTML elements
        for d in dom_candidates:
            label = str(d.get("label") or d.get("placeholder") or d.get("text") or "").strip()
            s = score_candidate(target_toks, None, {"title": label, "role": str(d.get("role") or d.get("tag") or "")})
            if label and target_low and label.casefold() == target_low:
                s = 0.92
            if s >= 0.45:
                x, y = float(d.get("x", 0)), float(d.get("y", 0))
                w, h = float(d.get("w", 40)), float(d.get("h", 24))
                out.append(
                    DetectedElement(
                        name=label,
                        role=str(d.get("role") or d.get("tag") or "dom"),
                        label=label,
                        x=x - w / 2,
                        y=y - h / 2,
                        w=w,
                        h=h,
                        visible=True,
                        enabled=bool(d.get("enabled", True)),
                        clickable=True,
                        confidence=min(0.88, s * 0.88),
                        identifier=str(d.get("id") or ""),
                        method="browser_dom",
                    )
                )

        # Tier 4b: OCR / visual candidates
        for o in ocr_candidates:
            txt = str(o.get("text") or o.get("label") or "").strip()
            s = score_candidate(target_toks, None, {"title": txt, "role": "AXStaticText"})
            if s >= 0.5:
                out.append(
                    DetectedElement(
                        name=txt,
                        role="ocr",
                        label=txt,
                        x=float(o.get("x", 0)),
                        y=float(o.get("y", 0)),
                        w=float(o.get("w", 40)),
                        h=float(o.get("h", 20)),
                        visible=True,
                        enabled=True,
                        clickable=True,
                        confidence=min(0.75, s * 0.75),
                        method="ocr",
                    )
                )

        # Tier 5: Coordinate fallback
        if fallback_xy is not None:
            fx, fy = fallback_xy
            out.append(
                DetectedElement(
                    name=target or "coordinate",
                    role="point",
                    label=target or "",
                    x=float(fx),
                    y=float(fy),
                    w=1.0,
                    h=1.0,
                    visible=True,
                    enabled=True,
                    clickable=True,
                    confidence=0.40,
                    method="coords",
                )
            )

        tier_rank = {m: i for i, m in enumerate(TIER_ORDER)}
        out.sort(key=lambda e: (not (e.visible and e.enabled and e.clickable), tier_rank.get(e.method, 99), -e.confidence))
        return out


def parse_dom_json(raw: str) -> list[dict[str, Any]]:
    try:
        data = json.loads(raw)
        els = data.get("els") if isinstance(data, dict) else []
        return [e for e in els if isinstance(e, dict)]
    except (ValueError, TypeError):
        return []
