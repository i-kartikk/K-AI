"""Mandatory 9-step Perception-Action-Verification (PAV) Engine.

  1. OBSERVE    — capture screen/app state & accessibility/DOM elements
  2. UNDERSTAND — identify active app, window, and target
  3. LOCATE     — hybrid 5-tier detection (AX id -> selector -> semantic -> DOM/OCR -> coords)
  4. VALIDATE   — ensure target is visible, enabled, sized, and clickable
  5. EXECUTE    — run mouse/keyboard action inside a single serialized queue
  6. WAIT       — adaptive async wait for app response
  7. VERIFY     — inspect resulting state against expected outcome
  8. RECOVER    — retry up to 3 attempts escalating detection methods
                  (NEVER blindly repeat side-effect actions like send/buy/delete)
  9. REPORT     — return verified outcome + structured debug record
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from .element_detector import DetectedElement, HybridElementDetector, validate_element
from .interaction_debugger import InteractionDebugger, InteractionRecord

DEFAULT_RECOVERY_TIERS: tuple[tuple[str, ...], ...] = (
    ("ax_id", "ax_selector", "semantic_ax"),
    ("browser_dom", "ocr"),
    ("coords",),
)


@dataclass
class PAVResult:
    ok: bool
    target: str
    attempts: int
    method: str
    coords: tuple[float, float] | None
    expected_state: str
    actual_state: str
    error: str = ""
    elapsed_ms: float = 0.0
    debug_record: InteractionRecord | None = None


class PAVEngine:
    """Serialized, verified computer-use interaction engine with smart retry & debugging."""

    def __init__(
        self,
        detector: HybridElementDetector | None = None,
        debugger: InteractionDebugger | None = None,
        *,
        max_attempts: int = 3,
    ) -> None:
        self.detector = detector or HybridElementDetector()
        self.debugger = debugger or InteractionDebugger()
        self.max_attempts = max(1, min(3, max_attempts))
        # Single interaction queue preventing concurrent mouse/keyboard conflicts.
        self._queue_lock = asyncio.Lock()
        self.cancelled = False

    def cancel(self) -> None:
        self.cancelled = True

    def reset_cancel(self) -> None:
        self.cancelled = False

    async def run_interaction(
        self,
        *,
        target: str,
        expected_state: str,
        observe: Callable[[], Awaitable[dict[str, Any]]],
        execute: Callable[[DetectedElement], Awaitable[None]],
        verify: Callable[[dict[str, Any]], bool],
        mouse_action: str = "click",
        keyboard_action: str = "",
        identifier: str | None = None,
        role_hint: str | None = None,
        fallback_xy: tuple[float, float] | None = None,
        side_effect: bool = False,
        wait_s: float = 0.12,
        timeout_s: float = 8.0,
    ) -> PAVResult:
        """Execute one target interaction through the mandatory 9-step PAV cycle."""
        t0 = time.perf_counter()
        async with self._queue_lock:
            last_error = ""
            last_method = ""
            last_coords: tuple[float, float] | None = None
            before_state = ""
            after_state = ""
            attempts = 0
            limit = 1 if side_effect else self.max_attempts

            for attempt in range(limit):
                if self.cancelled:
                    last_error = "cancelled"
                    break
                attempts = attempt + 1
                try:
                    # STEP 1 & 2: OBSERVE & UNDERSTAND
                    obs = await asyncio.wait_for(observe(), timeout=timeout_s)
                    if attempt == 0:
                        before_state = str(obs.get("state") or obs.get("app") or "")

                    # STEP 3: LOCATE (escalating detection tier on each retry)
                    preferred = DEFAULT_RECOVERY_TIERS[min(attempt, len(DEFAULT_RECOVERY_TIERS) - 1)]
                    el = self.detector.detect(
                        target,
                        ax_candidates=obs.get("ax") or (),
                        dom_candidates=obs.get("dom") or (),
                        ocr_candidates=obs.get("ocr") or (),
                        identifier=identifier,
                        role_hint=role_hint,
                        fallback_xy=fallback_xy,
                        preferred_methods=preferred,
                    )
                    if el is None:
                        # Fall back to any available tier on this attempt.
                        el = self.detector.detect(
                            target,
                            ax_candidates=obs.get("ax") or (),
                            dom_candidates=obs.get("dom") or (),
                            ocr_candidates=obs.get("ocr") or (),
                            identifier=identifier,
                            role_hint=role_hint,
                            fallback_xy=fallback_xy,
                        )

                    # STEP 4: VALIDATE
                    valid, why = validate_element(el)
                    if not valid or el is None:
                        last_error = why
                        continue

                    last_method = el.method
                    last_coords = el.center

                    # STEP 5: EXECUTE
                    await asyncio.wait_for(execute(el), timeout=timeout_s)

                    # STEP 6: WAIT (adaptive short yield for UI update)
                    if wait_s > 0:
                        await asyncio.sleep(wait_s)

                    # STEP 7: VERIFY
                    after = await asyncio.wait_for(observe(), timeout=timeout_s)
                    after_state = str(after.get("state") or after.get("app") or "")
                    if verify(after):
                        rec = InteractionRecord(
                            target=target,
                            detection_method=last_method,
                            coords=last_coords,
                            mouse_action=mouse_action,
                            keyboard_action=keyboard_action,
                            before_state=before_state,
                            after_state=after_state,
                            expected_state=expected_state,
                            actual_state=after_state,
                            ok=True,
                            retries=attempts - 1,
                        )
                        self.debugger.record(rec)
                        return PAVResult(
                            ok=True,
                            target=target,
                            attempts=attempts,
                            method=last_method,
                            coords=last_coords,
                            expected_state=expected_state,
                            actual_state=after_state,
                            elapsed_ms=(time.perf_counter() - t0) * 1000,
                            debug_record=rec,
                        )
                    # STEP 8: RECOVER (never blindly repeat side-effect actions)
                    last_error = f"expected state '{expected_state}', got '{after_state}'"
                    if side_effect:
                        break
                except asyncio.CancelledError:
                    last_error = "cancelled"
                    break
                except asyncio.TimeoutError:
                    last_error = f"timeout after {timeout_s}s"
                except Exception as exc:
                    last_error = f"{type(exc).__name__}: {exc}"

            # STEP 9: REPORT failure with full diagnostic record
            rec = InteractionRecord(
                target=target,
                detection_method=last_method,
                coords=last_coords,
                mouse_action=mouse_action,
                keyboard_action=keyboard_action,
                before_state=before_state,
                after_state=after_state,
                expected_state=expected_state,
                actual_state=after_state,
                ok=False,
                retries=max(0, attempts - 1),
                error=last_error,
            )
            self.debugger.record(rec)
            return PAVResult(
                ok=False,
                target=target,
                attempts=attempts,
                method=last_method,
                coords=last_coords,
                expected_state=expected_state,
                actual_state=after_state,
                error=last_error,
                elapsed_ms=(time.perf_counter() - t0) * 1000,
                debug_record=rec,
            )
