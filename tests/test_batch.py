"""The batch route (eval/batch.py), tested offline against a stand-in for the
Message Batches API. The point of every test here is money or sameness: the
route must give the forecasts the direct route gives, and it must never send
the same requests twice."""
import json
import re
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for sub in ("eval", "scripts"):
    sys.path.insert(0, str(ROOT / sub))

import batch as BT  # noqa: E402
import pilot as PL  # noqa: E402
import run_eval as RE  # noqa: E402
from synthetic_study import SimForecaster  # noqa: E402
from vmc import backends as B  # noqa: E402
from vmc.backends import CachedBackend, PendingCollector, ScriptedBackend, make_backend  # noqa: E402

QS = ["How many widgets fit in a crate of unusual size", "How many gizmos does a sprocket factory ship per year",
      "How many doodads would cover the floor of a hangar"]
ITEMS = [{"id": f"t:{i}", "split": "test", "question": q, "unit": "", "y": 10.0 ** (3 + i), "n_facts": 3, "suspect": False}
         for i, q in enumerate(QS)]
SIM = SimForecaster({q: 3.0 + i for i, q in enumerate(QS)}, rho_claimed=0.3)


def _kind(prompt):
    return "vmc" if "by decomposition" in prompt else "dq" if "as quantiles" in prompt else "point"


def _question(prompt):
    return QS.index(re.search(r"Question: (.*)\n", prompt).group(1))


# first attempts that come back unusable: the decomposition of question 0, and one ensemble member of question 1
BAD_FIRST = {(0, "vmc", 0), (1, "dq", 300)}


def reply(prompt, idx):
    if (_question(prompt), _kind(prompt), idx) in BAD_FIRST:
        return "Sorry, I cannot put a number on that."
    return SIM(prompt, idx)


def _message(text):
    usage = types.SimpleNamespace(input_tokens=300, output_tokens=1500, service_tier="batch",
                                  output_tokens_details=types.SimpleNamespace(thinking_tokens=1200))
    block = lambda t, **kw: types.SimpleNamespace(type=t, **kw)
    return types.SimpleNamespace(content=[block("thinking", thinking=""), block("text", text=text)],
                                 model="claude-sonnet-5-5", stop_reason="end_turn", usage=usage)


class FakeBatches:
    """Keeps what was created and answers it with `reply`. `errors(round, prompt)`
    marks requests that fail on the server side; `fail` makes `create` raise."""

    def __init__(self, state_path, errors=lambda rnd, prompt: False):
        self.state_path, self.errors = state_path, errors
        self.created: list[tuple[str, list]] = []
        self.status: dict[str, str] = {}
        self.canceled: set[str] = set()
        self.fail = None  # ("before" | "after", exception)

    def _counts(self, n):
        return types.SimpleNamespace(processing=0, succeeded=n, errored=0, canceled=0, expired=0)

    def list(self, limit=20):
        return types.SimpleNamespace(data=[types.SimpleNamespace(id=i, request_counts=self._counts(len(r)))
                                           for i, r in reversed(self.created)])

    def create(self, requests):
        requests = list(requests)
        if self.fail and self.fail[0] == "before":
            raise self.fail[1]
        bid = f"msgbatch_{len(self.created) + 1:03d}"
        self.created.append((bid, requests))
        if self.fail and self.fail[0] == "after":
            raise self.fail[1]
        return types.SimpleNamespace(id=bid, processing_status="in_progress", request_counts=self._counts(len(requests)))

    def retrieve(self, bid):
        n = len(dict(self.created)[bid])
        return types.SimpleNamespace(id=bid, processing_status=self.status.get(bid, "ended"), ended_at="2026-11-30T00:00:00Z",
                                     request_counts=self._counts(n))

    def cancel(self, bid):
        self.canceled.add(bid)
        self.status[bid] = "canceling"
        return types.SimpleNamespace(id=bid, processing_status="canceling", request_counts=self._counts(0))

    def results(self, bid):
        rnd = [i for i, _ in self.created].index(bid) + 1
        sent = BT.load_state(self.state_path)["batches"][rnd - 1]["requests"]
        for n, r in enumerate(reversed(dict(self.created)[bid])):  # any order: results are matched by id, not by position
            prompt = r["params"]["messages"][0]["content"]
            if bid in self.canceled and n >= 10:  # the server had answered ten requests when it was stopped
                yield types.SimpleNamespace(custom_id=r["custom_id"], result=types.SimpleNamespace(type="canceled"))
            elif self.errors(rnd, prompt):
                err = types.SimpleNamespace(type="error", error=types.SimpleNamespace(type="api_error", message="boom"))
                yield types.SimpleNamespace(custom_id=r["custom_id"], result=types.SimpleNamespace(type="errored", error=err))
            else:
                msg = _message(reply(prompt, sent[r["custom_id"]][1]))
                yield types.SimpleNamespace(custom_id=r["custom_id"], result=types.SimpleNamespace(type="succeeded", message=msg))


class FakeClient:
    def __init__(self, batches):
        self.messages = types.SimpleNamespace(batches=batches)
        self.options = []

    def with_options(self, **kw):
        self.options.append(kw)
        return self


@pytest.fixture
def rig(monkeypatch, tmp_path):
    pytest.importorskip("anthropic")
    monkeypatch.setenv("VMC_API_KEY", "not-a-real-key")
    monkeypatch.setattr(BT.time, "sleep", lambda s: None)
    cache, state = tmp_path / "cache.jsonl", tmp_path / "cache.batches.json"
    assert BT.state_path_for(cache) == state
    inner = B.AnthropicBackend("claude-sonnet-5-5")
    fake = FakeBatches(state)
    inner.client = FakeClient(fake)
    return types.SimpleNamespace(cached=CachedBackend(inner, cache), cache=cache, state=state, fake=fake, said=[],
                                 client=inner.client)


def _submit(rig, **kw):
    return BT.submit(ITEMS, rig.cached, rig.state, workers=2, send=True, out=rig.said.append, **kw)


def _fetch(rig, **kw):
    return BT.fetch(rig.cached, rig.state, out=rig.said.append, **kw)


def test_batch_route_gives_the_same_forecasts_as_direct_calls(rig):
    rig.fake.errors = lambda rnd, prompt: rnd == 1 and _question(prompt) == 2 and _kind(prompt) == "point"
    first = _submit(rig)
    assert first["needed"] == first["to_send"] == 13 * len(ITEMS) and first["second_attempts"] == 0
    assert rig.client.options == [{"max_retries": 0}]                    # a silent resend could create a second batch
    bid, sent = rig.fake.created[0]
    assert all(set(r["params"]) == {"model", "max_tokens", "system", "messages"} for r in sent)   # no sampling settings
    assert all(r["params"] == rig.cached.inner.request_params(r["params"]["system"], r["params"]["messages"][0]["content"])
               for r in sent)
    ids = [r["custom_id"] for r in sent]
    assert len(set(ids)) == len(ids) and all(re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", i) for i in ids)
    with pytest.raises(SystemExit, match="twice"):                       # nothing more goes out until this one is fetched
        _submit(rig)
    assert len(rig.fake.created) == 1

    got = _fetch(rig)["fetched"][0]
    assert (got["succeeded"], got["errored"], got["no_result"]) == (38, 1, 0)
    second = _submit(rig)                                                # two fresh attempts and the errored request again
    assert second["to_send"] == 3 and second["second_attempts"] == 2
    assert _fetch(rig)["fetched"][0]["succeeded"] == 3
    assert _submit(rig)["to_send"] == 0 and len(rig.fake.created) == 2   # nothing left, and nothing was sent for it

    via_batch = RE.run(ITEMS, make_backend("replay", str(rig.cache)), k=5, workers=2, progress=False)
    direct = RE.run(ITEMS, ScriptedBackend(reply), k=5, workers=2, progress=False)
    assert json.dumps(via_batch, sort_keys=True) == json.dumps(direct, sort_keys=True)
    assert via_batch[0]["forecasts"]["vmc"]["attempts"] == 2 and via_batch[2]["forecasts"]["point"]["attempts"] == 1

    replay = make_backend("replay", str(rig.cache))
    use = replay.usage()
    assert use["calls"] == use["batch"]["calls"] == 41 and use["batch"]["output_tokens"] == 41 * 1500
    rec = json.loads(rig.cache.read_text().splitlines()[0])
    assert rec["meta"]["via"] == "batch" and rec["meta"]["batch_id"] == bid and rec["meta"]["thinking_tokens"] == 1200
    for text in (rig.state.read_text(), rig.cache.read_text()):          # ids, hashes and replies only
        assert not any(w in text for w in ("widgets", "gizmos", "doodads", "Question", "not-a-real-key"))
    assert [b["status"] for b in BT.load_state(rig.state)["batches"]] == ["fetched", "fetched"]


def test_a_refused_batch_leaves_nothing_behind_and_an_unclear_one_blocks_the_next(rig):
    refused = Exception("credit balance too low")
    refused.status_code = 400
    rig.fake.fail = ("before", refused)
    with pytest.raises(SystemExit, match="nothing is owed"):
        _submit(rig)
    assert BT.load_state(rig.state)["batches"] == []

    rig.fake.fail = ("before", ConnectionError("dropped"))               # no answer and no batch on the server
    with pytest.raises(SystemExit, match="marker"):
        _submit(rig)
    assert [b["status"] for b in BT.load_state(rig.state)["batches"]] == ["submitting"]
    rig.fake.fail = None
    with pytest.raises(SystemExit, match="twice"):                       # blocked until someone has looked
        _submit(rig)
    with pytest.raises(SystemExit, match="repair"):
        _fetch(rig)
    assert rig.fake.created == []
    BT.repair(rig.state, drop=True, out=rig.said.append)
    assert _submit(rig)["batch_id"] == "msgbatch_001"


def test_a_batch_created_behind_a_dropped_connection_is_found_not_sent_again(rig):
    rig.fake.fail = ("after", ConnectionError("dropped"))                # the server created it, the answer got lost
    assert _submit(rig)["batch_id"] == "msgbatch_001"
    assert len(rig.fake.created) == 1
    entry = BT.load_state(rig.state)["batches"][0]
    assert (entry["id"], entry["status"], entry["n_requests"]) == ("msgbatch_001", "submitted", 39)


def test_fetch_waits_for_an_open_batch_and_keeps_the_first_reply_for_a_key(rig):
    _submit(rig)
    bid = rig.fake.created[0][0]
    rig.fake.status[bid] = "in_progress"
    assert _fetch(rig) == {"fetched": [], "open": [bid]}
    assert not rig.cache.exists() and BT.load_state(rig.state)["batches"][0]["status"] == "submitted"
    polls = []

    def nap(seconds):
        polls.append(seconds)
        rig.fake.status[bid] = "ended"

    key = rig.fake.created[0][1][0]["custom_id"]
    assert rig.cached.put_record(key, 0.0, 0, "abc", "the reply that was there first", {}) is True
    got = _fetch(rig, wait=True, poll=7, sleep=nap)["fetched"][0]
    assert polls == [7] and got["succeeded"] == 39 and got["already_cached"] == 1
    assert rig.cached.peek(key) == "the reply that was there first"
    assert _fetch(rig) == {"fetched": [], "open": []}                   # a second fetch changes nothing
    assert len(rig.cache.read_text().splitlines()) == 39


def test_cancel_stops_an_open_batch_and_the_unanswered_requests_are_planned_again(rig):
    _submit(rig)
    bid = rig.fake.created[0][0]
    assert BT.cancel(rig.cached, rig.state, out=rig.said.append) == [bid]
    assert _fetch(rig) == {"fetched": [], "open": [bid]}                # still winding down
    rig.fake.status[bid] = "ended"
    got = _fetch(rig)["fetched"][0]
    assert (got["succeeded"], got["canceled"], got["no_result"]) == (10, 29, 0)
    again = _submit(rig)
    assert again["to_send"] - again["second_attempts"] == 29           # nothing answered is asked twice
    assert BT.cancel(rig.cached, rig.state, out=rig.said.append) == [rig.fake.created[1][0]]


def test_a_batch_is_fetched_with_the_settings_it_was_sent_with(rig, monkeypatch):
    _submit(rig)
    other = B.AnthropicBackend("claude-sonnet-5-5", effort="low")
    other.client = rig.client
    with pytest.raises(SystemExit, match="same --backend"):
        BT.fetch(CachedBackend(other, rig.cache), rig.state, out=rig.said.append)


def test_second_attempt_is_planned_only_after_the_first_came_back_invalid(tmp_path):
    cached = CachedBackend(ScriptedBackend(lambda p, i: 1 / 0, name="never-called"), tmp_path / "c.jsonl")
    one = ITEMS[:1]
    pending = BT.plan(one, cached, workers=1)
    assert len(pending) == 13 and all(r["sample_index"] % 100 == 0 for r in pending.values())
    for k, r in pending.items():                                         # answer every first attempt
        cached.put_record(k, r["temperature"], r["sample_index"], "x", reply(r["prompt"], r["sample_index"]), {})
    again = BT.plan(one, cached, workers=1)
    assert [(_kind(r["prompt"]), r["sample_index"]) for r in again.values()] == [("vmc", 1)]
    col = PendingCollector(cached)
    assert col.complete("s", "p", 0.0, 500) == "" and col.complete("s", "p", 0.0, 501) == ""
    assert [r["sample_index"] for r in col.pending.values()] == [500]


def test_state_file_survives_a_round_trip(tmp_path):
    state = {"version": 1, "batches": [{"id": "msgbatch_x", "status": "submitted", "round": 1, "created": "t", "n_requests": 2,
                                        "backend": "b", "config_key": "c", "requests": {"k2": [1.0, 100, "h2"], "k1": [0.0, 0, "h1"]}}]}
    BT.save_state(tmp_path / "s.json", state)
    text = (tmp_path / "s.json").read_text()
    assert BT.load_state(tmp_path / "s.json") == state and text.count("\n") < 20 and '"k1": [0.0, 0, "h1"]' in text
    assert not (tmp_path / "s.json.tmp").exists()


def test_pilot_projection_scales_cost_per_question_and_halves_it_for_batch():
    std = {"input_tokens": 1000, "output_tokens": 2000, "stop_reason": "end_turn", "served_model": "m", "seconds": 4.0}
    bat = {**std, "via": "batch", "thinking_tokens": 1500}
    del bat["seconds"]
    s = PL.summarize([std] * 13 + [bat] * 13, n_questions=2, n_items=100, price_in=2.0, price_out=10.0)
    per_call = 1000 / 1e6 * 2.0 + 2000 / 1e6 * 10.0
    assert s["pilot_cost_usd"] == round(13 * per_call + 13 * per_call / 2, 3)
    assert s["full_run"] == {"items": 100, "calls_without_repeats": 1300, "projected_calls": 1300,
                             "projected_cost_usd_standard": round(13 * per_call * 100, 2),
                             "projected_cost_usd_batch": round(13 * per_call * 100 / 2, 2)}
    assert s["routes"] == {"standard": 13, "batch": 13} and s["thinking_tokens"] == 13 * 1500
    assert s["seconds_per_call"] == {"median": 4.0, "max": 4.0}
    assert [i["id"] for i in PL.pilot_items([1, 2])] == ["pilot:1", "pilot:2"] and len(PL.pilot_items()) == 3


def test_spending_limit_stops_the_run_and_counts_what_the_cache_already_holds(tmp_path):
    class Paid:  # every call costs 2 USD at the prices below
        name, calls = "paid", 0

        def complete_with_meta(self, system, prompt, temperature, sample_index=0):
            Paid.calls += 1
            return f"reply to {prompt}", {"input_tokens": 500_000, "output_tokens": 100_000}

    be = B.with_budget(Paid(), tmp_path / "c.jsonl", max_usd=5.0, price_in=2.0, price_out=10.0)
    assert [be.complete("s", p, 0.0) for p in ("a", "b", "c")] == ["reply to a", "reply to b", "reply to c"]   # 2, 4, 6 USD
    with pytest.raises(B.BudgetExceeded, match="limit is \\$5.00"):
        be.complete("s", "d", 0.0)
    assert Paid.calls == 3 and be.complete("s", "a", 0.0) == "reply to a"   # the fourth was never sent; cached replies stay free
    again = B.with_budget(Paid(), tmp_path / "c.jsonl", max_usd=5.0, price_in=2.0, price_out=10.0)
    assert again.inner.spent == pytest.approx(6.0) and again.key("s", "a", 0.0, 0) == CachedBackend(Paid(), tmp_path / "x").key("s", "a", 0.0, 0)
    with pytest.raises(B.BudgetExceeded):                                # a restart does not start a new allowance
        again.complete("s", "d", 0.0)
    roomy = B.with_budget(Paid(), tmp_path / "c.jsonl", max_usd=7.0, price_in=2.0, price_out=10.0)
    assert roomy.complete("s", "d", 0.0) == "reply to d" and Paid.calls == 4


def test_key_comes_from_its_own_variable_and_a_spend_cap_is_not_waited_out(monkeypatch):
    anthropic = pytest.importorskip("anthropic")
    import httpx2

    monkeypatch.delenv("VMC_API_KEY", raising=False)
    assert B._api_key() is None
    monkeypatch.setenv("VMC_API_KEY", ' "sk-test-123"\n')
    assert B._api_key() == "sk-test-123"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "some-other-key")
    be = B.AnthropicBackend("claude-sonnet-5-5")
    assert be.client.api_key == "sk-test-123"                           # the dedicated variable wins
    monkeypatch.setattr(B.time, "sleep", lambda s: None)
    req, calls = httpx2.Request("POST", "https://api.anthropic.com/v1/messages"), []

    def capped(**kw):
        calls.append(1)
        raise anthropic.RateLimitError("cap", response=httpx2.Response(429, request=req),
                                       body={"error": {"type": "rate_limit_error", "details": {"error_code": "enforced_spend_limit_reached"}}})

    be.client = types.SimpleNamespace(messages=types.SimpleNamespace(create=capped))
    with pytest.raises(anthropic.RateLimitError):
        be.complete("s", "p", 0.0)
    assert len(calls) == 1
