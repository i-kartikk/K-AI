"""Unified Jarvis-style skills package for Kartik's AI."""

from __future__ import annotations

from .agent_loop import AgentRunReport, AgentStep, AutonomousAgent
from .app_integrations import register_app_integration_tools
from .browser_tools import register_browser_tools
from .element_detector import DetectedElement, HybridElementDetector, validate_element
from .interaction_debugger import InteractionDebugger, InteractionRecord
from .loader import SkillLoader, SkillSpec
from .macos_tools import register_macos_tools
from .pav_engine import PAVEngine, PAVResult
from .registry import ToolDef, ToolRegistry, ToolResult, redact_secrets
from .system_awareness import register_system_awareness_tools


def build_default_registry() -> ToolRegistry:
    """Create the unified ToolRegistry populated with macOS, browser, system awareness, and app integration tools."""
    reg = ToolRegistry()
    register_macos_tools(reg)
    register_browser_tools(reg)
    register_system_awareness_tools(reg)
    register_app_integration_tools(reg)
    return reg


__all__ = [
    "AutonomousAgent",
    "AgentRunReport",
    "AgentStep",
    "DetectedElement",
    "HybridElementDetector",
    "InteractionDebugger",
    "InteractionRecord",
    "PAVEngine",
    "PAVResult",
    "SkillLoader",
    "SkillSpec",
    "ToolDef",
    "ToolRegistry",
    "ToolResult",
    "build_default_registry",
    "redact_secrets",
    "validate_element",
]
