"""LLM backends with an exact-replay cache.

Every call is keyed by (backend name, request settings, system, prompt,
temperature, sample_index). Re-running an experiment with the same cache file
makes zero API calls and reproduces results bit for bit. Ship the cache with
results. The cache stores replies and a hash of each prompt, never the prompt
text, so it can be published without redistributing the questions.

The Anthropic key is read from VMC_API_KEY, or from the SDK's usual places if
that is not set. It is never written to the cache, a log or a result file.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from pathlib import Path
from typing import Protocol


class Backend(Protocol):
    name: str

    def complete(self, system: str, prompt: str, temperature: float, sample_index: int = 0) -> str: ...


API_KEY_ENV = "VMC_API_KEY"


def _api_key() -> str | None:
    """The key from VMC_API_KEY, with stray spaces and quotes removed. A
    variable of its own keeps the experiment's key apart from whatever
    ANTHROPIC_API_KEY means to other tools on the same machine. When it is
    not set, the SDK's own lookup applies (ANTHROPIC_API_KEY and so on)."""
    return os.environ.get(API_KEY_ENV, "").strip().strip("'\"").strip() or None


def _error_code(e) -> str | None:
    """`error.details.error_code` of an API error, if it has one."""
    try:
        return e.body["error"]["details"]["error_code"]
    except Exception:
        return None


def prompt_hash(prompt: str) -> str:
    return hashlib.sha256(prompt.encode()).hexdigest()[:12]


class AnthropicBackend:
    """Messages API, one user turn per call.

    Sampling: the current SDK (2.x, API version 2026-10-21) rejects
    `temperature`, so it is never sent and every call is one draw at the
    model's default sampling. `temperature_supported` is False and the run
    metadata records it.

    Thinking and effort are left at the API defaults unless `effort` is given
    (for claude-sonnet-5-5 the defaults are adaptive thinking at effort
    "high"). Thinking tokens count toward `max_tokens`, so the limit is set
    well above the longest reply: with a tight limit a reply is cut off
    mid-JSON, and the longer decomposition replies would fail more often than
    the short direct ones.

    No fallback to another model is configured on purpose. In an experiment
    every reply has to come from the model under test, so a refusal comes back
    as an empty reply and is counted as a failed forecast."""

    def __init__(self, model: str = "claude-sonnet-5-5", max_tokens: int = 16000, effort: str | None = None,
                 max_attempts: int = 20):
        import anthropic  # optional dependency

        key = _api_key()
        self.client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()
        self.model, self.max_tokens, self.effort = model, max_tokens, effort
        self.max_attempts = max_attempts
        self.name = f"anthropic:{model}"
        self.temperature_supported = False
        self.config_key = f"max_tokens={max_tokens};thinking=api-default;effort={effort or 'api-default'}"
        self.sdk_version = anthropic.__version__

    def request_params(self, system: str, prompt: str) -> dict:
        """The request body. A direct call and a batch entry are built from
        this one function, so the two routes cannot drift apart."""
        kw = {"model": self.model, "max_tokens": self.max_tokens, "system": system,
              "messages": [{"role": "user", "content": prompt}]}
        if self.effort:
            kw["output_config"] = {"effort": self.effort}
        return kw

    def read_message(self, msg) -> tuple[str, dict]:
        """The reply text (text blocks only, thinking blocks are skipped) and
        what is only known afterwards: served model, stop reason, tokens."""
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        usage = getattr(msg, "usage", None)
        meta = {"served_model": getattr(msg, "model", None), "stop_reason": getattr(msg, "stop_reason", None),
                "input_tokens": getattr(usage, "input_tokens", None), "output_tokens": getattr(usage, "output_tokens", None),
                "sdk": self.sdk_version}
        thinking = getattr(getattr(usage, "output_tokens_details", None), "thinking_tokens", None)
        if thinking is not None:
            meta["thinking_tokens"] = thinking
        if getattr(usage, "service_tier", None):
            meta["service_tier"] = usage.service_tier
        return text, meta

    def _create(self, system, prompt):
        """One request. Rate limits, server errors and dropped connections are
        waited out (on top of the SDK's own retries), because a run is several
        thousand calls and one transient error should not end it. Errors that
        a retry cannot fix (bad request, authentication, unknown model, the
        monthly spend cap) raise."""
        import anthropic

        delay = 2.0
        for attempt in range(self.max_attempts):
            try:
                return self.client.messages.create(**self.request_params(system, prompt))
            except anthropic.RateLimitError as e:
                if _error_code(e) == "enforced_spend_limit_reached":
                    raise  # the account's monthly cap: waiting does not help
                last, wait = e, float(e.response.headers.get("retry-after", delay))
            except anthropic.APIStatusError as e:
                if e.status_code < 500:
                    raise
                last, wait = e, delay
            except anthropic.APIConnectionError as e:
                last, wait = e, delay
            if attempt == self.max_attempts - 1:
                raise last
            time.sleep(min(max(wait, 1.0), 120.0))
            delay = min(delay * 2, 60.0)

    def complete_with_meta(self, system, prompt, temperature, sample_index=0):
        t0 = time.monotonic()
        text, meta = self.read_message(self._create(system, prompt))
        meta["seconds"] = round(time.monotonic() - t0, 1)
        return text, meta

    def complete(self, system, prompt, temperature, sample_index=0):
        return self.complete_with_meta(system, prompt, temperature, sample_index)[0]


class OpenAIBackend:
    def __init__(self, model: str = "gpt-4.1", max_tokens: int = 2000):
        import openai  # optional dependency

        self.client = openai.OpenAI()
        self.model, self.max_tokens = model, max_tokens
        self.name = f"openai:{model}"
        self.config_key = f"max_tokens={max_tokens}"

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
    """Wraps a backend (or None for replay-only) with a JSONL cache.

    The key covers the backend name and its request settings (`config_key`:
    max_tokens, thinking, effort), so changing a setting that changes replies
    cannot silently reuse old replies. Each record also stores what cannot be
    part of the key because it is only known afterwards: the model id the
    provider actually served, the stop reason and the token counts. A provider
    can change the model behind a name; `served_models()` shows whether that
    happened during a run.

    Identical requests made at the same moment by several threads are sent
    once. Without that, two threads could each get a different reply for the
    same key and a replay could not reproduce the run."""

    def __init__(self, inner: Backend | None, path: str | os.PathLike, name: str | None = None):
        self.inner, self.path = inner, Path(path)
        self._lock = threading.Lock()
        self._inflight: dict[str, threading.Event] = {}
        self._mem: dict[str, str] = {}
        self._meta: dict[str, dict] = {}
        self.hits = self.misses = 0
        self.temperature_supported = getattr(inner, "temperature_supported", None)
        names, configs = set(), set()
        if self.path.exists():
            for line in self.path.read_text().splitlines():
                if line.strip():
                    rec = json.loads(line)
                    self._mem[rec["key"]] = rec["response"]
                    self._meta[rec["key"]] = rec.get("meta") or {}
                    names.add(rec.get("backend"))
                    configs.add(rec.get("config_key", ""))
        if inner is not None:
            self.name = name or inner.name
            self.config_key = getattr(inner, "config_key", "")
        else:  # replay: take the name and settings from the cache itself unless told otherwise
            if name is None and len(names) != 1:
                raise ValueError(f"replay needs a backend name; the cache holds {sorted(map(str, names))}")
            self.name = name or names.pop()
            if len(configs) > 1:
                raise ValueError(f"cache mixes request settings {sorted(configs)}; replay one at a time")
            self.config_key = configs.pop() if configs else ""

    def key(self, system, prompt, temperature, sample_index) -> str:
        parts = [self.name, system, prompt, round(float(temperature), 4), int(sample_index)]
        if self.config_key:
            parts.append(self.config_key)
        return hashlib.sha256(json.dumps(parts).encode()).hexdigest()

    def complete(self, system, prompt, temperature, sample_index=0):
        k = self.key(system, prompt, temperature, sample_index)
        while True:
            with self._lock:
                if k in self._mem:
                    self.hits += 1
                    return self._mem[k]
                if self.inner is None:
                    raise CacheMiss(k)
                waiting = self._inflight.get(k)
                if waiting is None:
                    mine = self._inflight[k] = threading.Event()
            if waiting is None:
                break
            waiting.wait()  # another thread is fetching this key; then read it from the cache
        try:
            if hasattr(self.inner, "complete_with_meta"):
                out, meta = self.inner.complete_with_meta(system, prompt, temperature, sample_index)
            else:
                out, meta = self.inner.complete(system, prompt, temperature, sample_index), {}
            with self._lock:
                self.misses += 1
                self._write(k, temperature, sample_index, prompt_hash(prompt), out, meta)
            return out
        finally:
            with self._lock:
                self._inflight.pop(k, None)
            mine.set()

    def _write(self, k, temperature, sample_index, prompt_sha, out, meta):
        """Append one record. The caller holds the lock."""
        self._mem[k], self._meta[k] = out, meta
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as f:
            f.write(json.dumps({"key": k, "backend": self.name, "config_key": self.config_key,
                                "temperature": temperature, "sample_index": sample_index, "prompt_sha": prompt_sha,
                                "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                "meta": meta, "response": out}) + "\n")

    def peek(self, key: str) -> str | None:
        """The cached reply for a key, or None. Makes no call."""
        with self._lock:
            return self._mem.get(key)

    def meta_of(self, key: str) -> dict:
        with self._lock:
            return dict(self._meta.get(key) or {})

    def put_record(self, key, temperature, sample_index, prompt_sha, response, meta) -> bool:
        """Store a reply that was fetched outside `complete` (a batch result).
        The first reply stored for a key is the one that counts: if the key is
        already there nothing is written and False is returned."""
        with self._lock:
            if key in self._mem:
                return False
            self._write(key, temperature, sample_index, prompt_sha, response, meta)
            return True

    def served_models(self) -> dict[str, int]:
        """How many cached replies each served model id produced."""
        out: dict[str, int] = {}
        for m in self._meta.values():
            sm = str(m.get("served_model"))
            out[sm] = out.get(sm, 0) + 1
        return out

    def usage(self) -> dict:
        """Token totals and stop reasons over every cached reply. Replies that
        came through the batch route are also totalled on their own, because
        they are billed at half price."""
        tot = {"calls": len(self._meta), "input_tokens": 0, "output_tokens": 0, "stop_reasons": {}}
        batch = {"calls": 0, "input_tokens": 0, "output_tokens": 0}
        for m in self._meta.values():
            tot["input_tokens"] += m.get("input_tokens") or 0
            tot["output_tokens"] += m.get("output_tokens") or 0
            sr = str(m.get("stop_reason"))
            tot["stop_reasons"][sr] = tot["stop_reasons"].get(sr, 0) + 1
            if m.get("via") == "batch":
                batch["calls"] += 1
                batch["input_tokens"] += m.get("input_tokens") or 0
                batch["output_tokens"] += m.get("output_tokens") or 0
        if batch["calls"]:
            tot["batch"] = batch
        return tot


class PendingCollector:
    """Stands in for the API while a batch is being planned. A reply that is
    already in the cache is returned as it is. Any other request is written
    down and answered with an empty reply, so the pipeline runs to its end and
    every request it still needs is known. Nothing is sent.

    An empty reply is invalid, so the pipeline asks at once for the follow-up
    attempt (cache index + 1, see `elicit._elicit`). That follow-up is not due
    yet: it may only be sent once the first attempt has really come back
    invalid. A request is therefore left out while the request one index below
    it is itself waiting for an answer."""

    def __init__(self, cached: CachedBackend):
        self.cached = cached
        self.name, self.config_key = cached.name, cached.config_key
        self.temperature_supported = cached.temperature_supported
        self.pending: dict[str, dict] = {}
        self._lock = threading.Lock()

    def complete(self, system, prompt, temperature, sample_index=0):
        k = self.cached.key(system, prompt, temperature, sample_index)
        hit = self.cached.peek(k)
        if hit is not None:
            return hit
        with self._lock:
            if self.cached.key(system, prompt, temperature, sample_index - 1) not in self.pending:
                self.pending.setdefault(k, {"system": system, "prompt": prompt, "temperature": temperature,
                                            "sample_index": sample_index})
        return ""


class BudgetExceeded(RuntimeError):
    """The spending limit of a run was reached; nothing more was sent."""


class BudgetGuard:
    """Stops a run once its paid calls have cost more than a limit. It sits
    between the cache and the live backend, so replies served from the cache
    are free and do not count. Calls already on their way when the limit is
    reached still finish: at most one per worker."""

    def __init__(self, inner, max_usd: float, price_in: float, price_out: float, spent: float = 0.0):
        self.inner, self.max_usd, self.price_in, self.price_out, self.spent = inner, max_usd, price_in, price_out, spent
        self.name = inner.name
        self.config_key = getattr(inner, "config_key", "")
        self.temperature_supported = getattr(inner, "temperature_supported", None)
        self._lock = threading.Lock()

    def cost(self, input_tokens, output_tokens) -> float:
        return (input_tokens or 0) / 1e6 * self.price_in + (output_tokens or 0) / 1e6 * self.price_out

    def complete_with_meta(self, system, prompt, temperature, sample_index=0):
        with self._lock:
            if self.spent >= self.max_usd:
                raise BudgetExceeded(f"the run has cost ${self.spent:.2f} and the limit is ${self.max_usd:.2f}; "
                                     "nothing more was sent")
        if hasattr(self.inner, "complete_with_meta"):
            text, meta = self.inner.complete_with_meta(system, prompt, temperature, sample_index)
        else:
            text, meta = self.inner.complete(system, prompt, temperature, sample_index), {}
        with self._lock:
            self.spent += self.cost(meta.get("input_tokens"), meta.get("output_tokens"))
        return text, meta

    def complete(self, system, prompt, temperature, sample_index=0):
        return self.complete_with_meta(system, prompt, temperature, sample_index)[0]


def with_budget(inner, cache, max_usd: float, price_in: float, price_out: float) -> CachedBackend:
    """A cached backend that refuses to spend more than `max_usd` in total.
    What the cache file already holds counts toward the limit, so a run that
    is stopped and started again keeps counting where it left off."""
    guard = BudgetGuard(inner, max_usd, price_in, price_out)
    cached = CachedBackend(guard, cache)
    use = cached.usage()
    guard.spent = guard.cost(use["input_tokens"], use["output_tokens"])
    return cached


class ScriptedBackend:
    """Test double: returns responses from a function of (prompt, sample_index)."""

    def __init__(self, fn, name: str = "scripted"):
        self.fn, self.name = fn, name

    def complete(self, system, prompt, temperature, sample_index=0):
        return self.fn(prompt, sample_index)


def make_backend(spec: str, cache: str | None, max_usd: float | None = None,
                 price_in: float = 2.0, price_out: float = 10.0) -> Backend:
    """spec: 'anthropic:<model>', 'openai:<model>', 'replay' or 'replay:<name>'.
    'replay' makes no API call; the backend name and request settings are read
    from the cache file. With `max_usd` the run stops once the calls in the
    cache file have cost that much (prices in USD per million tokens)."""
    provider, _, model = spec.partition(":")
    if provider == "replay":
        if not cache:
            raise ValueError("replay needs a cache file")
        return CachedBackend(None, cache, name=model or None)
    inner = {"anthropic": AnthropicBackend, "openai": OpenAIBackend}[provider](model)
    if max_usd is not None:
        if not cache:
            raise ValueError("a spending limit needs a cache file")
        return with_budget(inner, cache, max_usd, price_in, price_out)
    return CachedBackend(inner, cache) if cache else inner
