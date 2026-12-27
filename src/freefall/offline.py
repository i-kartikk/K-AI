"""Automatic offline fallback to local Ollama for Kartik's AI.

When a cloud provider cannot be reached (no Wi-Fi, DNS failure, timeout,
connection refused), `OfflineFallbackProvider` checks local Ollama
(`http://127.0.0.1:11434/api/tags`) and transparently switches to the best
installed local model (e.g. `qwen3.5:2b` on Mac M2). Online tasks use the
primary cloud model with zero overhead.
"""

from __future__ import annotations

import json
import socket
import urllib.request
from typing import AsyncIterator, Callable

import httpx

LOCAL_VENDORS = frozenset({"ollama", "lmstudio", "vllm", "fake", "mock", "scripted"})
_SKIP_TOKENS = ("embed", "nomic-embed", "bge-", "e5-", "rerank")
_PREFERRED_PREFIXES = (
    "qwen3.5",
    "qwen2.5vl",
    "qwen3-vl",
    "qwen2.5-vl",
    "llama3.2-vision",
    "llava",
    "gemma3",
    "qwen3",
    "gemma",
    "llama3",
)
OLLAMA_TAGS_URL = "http://127.0.0.1:11434/api/tags"


def is_local_spec(spec: str) -> bool:
    vendor = (spec or "").partition(":")[0].strip().lower()
    return vendor in LOCAL_VENDORS


def is_network_error(exc: BaseException) -> bool:
    if isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.TransportError, socket.gaierror, OSError)):
        return True
    msg = str(exc).lower()
    return any(
        tok in msg
        for tok in (
            "nodename nor servname",
            "name or service not known",
            "network is unreachable",
            "connection refused",
            "connection error",
            "failed to resolve",
            "temporary failure in name resolution",
            "timed out",
            "offline",
        )
    )


def ollama_models(url: str = OLLAMA_TAGS_URL, timeout_s: float = 0.4) -> list[str]:
    try:
        with urllib.request.urlopen(url, timeout=timeout_s) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        out = []
        for m in data.get("models") or []:
            name = str(m.get("name") or "").strip()
            if name and not any(tok in name.lower() for tok in _SKIP_TOKENS):
                out.append(name)
        return out
    except Exception:
        return []


def pick_ollama_model(models: list[str] | None = None) -> str | None:
    pool = ollama_models() if models is None else [m for m in models if not any(t in m.lower() for t in _SKIP_TOKENS)]
    if not pool:
        return None
    for prefix in _PREFERRED_PREFIXES:
        for name in pool:
            if name.lower().startswith(prefix):
                return name
    return pool[0]


class OfflineFallbackProvider:
    """Wraps a cloud provider and transparently falls back to local Ollama when offline."""

    def __init__(self, primary, config, on_fallback: Callable[[str], None] | None = None):
        self._primary = primary
        self._config = config
        self._on_fallback = on_fallback
        self._active = primary
        self._used_offline = False

    @property
    def name(self) -> str:
        return getattr(self._active, "name", "unknown")

    @property
    def timing(self):
        return getattr(self._active, "timing", None)

    @property
    def coordinate_space(self):
        return getattr(self._active, "coordinate_space", "pixels")

    def __getattr__(self, item: str):
        return getattr(self._active, item)

    async def warm(self) -> None:
        w = getattr(self._primary, "warm", None)
        if w is not None:
            try:
                await w()
            except Exception:
                pass

    def _switch_to_ollama(self):
        from .providers import get_provider

        model_name = pick_ollama_model()
        if not model_name:
            return None
        spec = f"ollama:{model_name}"
        local = get_provider(spec, self._config)
        self._active = local
        self._used_offline = True
        if self._on_fallback is not None:
            self._on_fallback(spec)
        return local

    async def stream(self, messages, images=(), max_tokens: int = 1024) -> AsyncIterator[str]:
        emitted = False
        try:
            async for chunk in self._active.stream(messages, images=images, max_tokens=max_tokens):
                emitted = True
                yield chunk
            return
        except Exception as exc:
            if emitted or self._used_offline or not is_network_error(exc):
                raise
            local = self._switch_to_ollama()
            if local is None:
                raise
            async for chunk in local.stream(messages, images=images, max_tokens=max_tokens):
                yield chunk
