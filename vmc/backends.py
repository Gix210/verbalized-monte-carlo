"""LLM backends with an exact-replay cache.

Every call is keyed by (provider, model, system, prompt, temperature,
sample_index). Re-running an experiment with the same cache file makes zero
API calls and reproduces results bit for bit. Ship the cache with results.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
from pathlib import Path
from typing import Protocol


class Backend(Protocol):
    name: str

    def complete(self, system: str, prompt: str, temperature: float, sample_index: int = 0) -> str: ...


class AnthropicBackend:
    def __init__(self, model: str = "claude-sonnet-5-5", max_tokens: int = 2000):
        import anthropic  # optional dependency

        import inspect

        self.client = anthropic.Anthropic()
        self.model, self.max_tokens = model, max_tokens
        self.name = f"anthropic:{model}"
        # Recent SDK versions (2.x) no longer accept a sampling temperature.
        # When absent, every call uses the model's default sampling, so the
        # "T=0" single runs are simply one sample. Recorded in run metadata.
        self.temperature_supported = "temperature" in inspect.signature(self.client.messages.create).parameters

    def complete(self, system, prompt, temperature, sample_index=0):
        kw = {"temperature": temperature} if self.temperature_supported else {}
        msg = self.client.messages.create(model=self.model, max_tokens=self.max_tokens, system=system,
                                          messages=[{"role": "user", "content": prompt}], **kw)
        return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")


class OpenAIBackend:
    def __init__(self, model: str = "gpt-4.1", max_tokens: int = 2000):
        import openai  # optional dependency

        self.client = openai.OpenAI()
        self.model, self.max_tokens = model, max_tokens
        self.name = f"openai:{model}"

        self.temperature_supported = True

    def complete(self, system, prompt, temperature, sample_index=0):
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
        try:
            r = self.client.chat.completions.create(model=self.model, temperature=temperature,
                                                    max_completion_tokens=self.max_tokens, messages=msgs)
        except Exception as e:  # some reasoning models reject temperature
            if "temperature" not in str(e):
                raise
            self.temperature_supported = False
            r = self.client.chat.completions.create(model=self.model, max_completion_tokens=self.max_tokens,
                                                    messages=msgs)
        return r.choices[0].message.content or ""


class CacheMiss(KeyError):
    pass


class CachedBackend:
    """Wraps a backend (or None for replay-only) with a JSONL cache."""

    def __init__(self, inner: Backend | None, path: str | os.PathLike, name: str | None = None):
        self.inner, self.path = inner, Path(path)
        self.name = name or (inner.name if inner else "replay")
        self._lock = threading.Lock()
        self._mem: dict[str, str] = {}
        self.hits = self.misses = 0
        self.temperature_supported = getattr(inner, "temperature_supported", None)
        if self.path.exists():
            for line in self.path.read_text().splitlines():
                if line.strip():
                    rec = json.loads(line)
                    self._mem[rec["key"]] = rec["response"]

    def key(self, system, prompt, temperature, sample_index) -> str:
        blob = json.dumps([self.name, system, prompt, round(float(temperature), 4), int(sample_index)])
        return hashlib.sha256(blob.encode()).hexdigest()

    def complete(self, system, prompt, temperature, sample_index=0):
        k = self.key(system, prompt, temperature, sample_index)
        if k in self._mem:
            self.hits += 1
            return self._mem[k]
        if self.inner is None:
            raise CacheMiss(k)
        self.misses += 1
        out = self.inner.complete(system, prompt, temperature, sample_index)
        with self._lock:
            self._mem[k] = out
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a") as f:
                f.write(json.dumps({"key": k, "backend": self.name, "temperature": temperature,
                                    "sample_index": sample_index, "prompt_sha": hashlib.sha256(prompt.encode()).hexdigest()[:12],
                                    "response": out}) + "\n")
        return out


class ScriptedBackend:
    """Test double: returns responses from a function of (prompt, sample_index)."""

    def __init__(self, fn, name: str = "scripted"):
        self.fn, self.name = fn, name

    def complete(self, system, prompt, temperature, sample_index=0):
        return self.fn(prompt, sample_index)


def make_backend(spec: str, cache: str | None) -> Backend:
    """spec: 'anthropic:<model>', 'openai:<model>', or 'replay:<name>'."""
    provider, _, model = spec.partition(":")
    if provider == "replay":
        if not cache:
            raise ValueError("replay needs a cache file")
        return CachedBackend(None, cache, name=model)
    inner = {"anthropic": AnthropicBackend, "openai": OpenAIBackend}[provider](model)
    return CachedBackend(inner, cache) if cache else inner
