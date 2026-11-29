"""Send the run through the Message Batches API: the same requests, answered
within a day instead of at once, at half the price.

    # 1. count what would be sent (sends nothing), then send it
    python eval/batch.py plan   --fermi-dir ../fermi --cache results/cache_sonnet.jsonl
    python eval/batch.py submit --fermi-dir ../fermi --cache results/cache_sonnet.jsonl --yes
    # 2. collect the answers into the cache
    python eval/batch.py fetch  --cache results/cache_sonnet.jsonl --wait
    # 3. repeat 1 and 2 until `plan` says nothing is left. The second round
    #    holds the one fresh attempt for every reply that came back invalid.
    # 4. build the forecasts from the cache; this step cannot call the API
    python eval/run_eval.py --fermi-dir ../fermi --backend replay \
        --cache results/cache_sonnet.jsonl --out results/forecasts_sonnet.jsonl

The requests are found by running the real pipeline against a stand-in
backend (`PendingCollector`) that answers from the cache and writes down
everything else. The request bodies come from the same function as direct
calls (`AnthropicBackend.request_params`) and the answers go into the same
cache in the same format, so the forecasts do not depend on the route.

Each batch is recorded in a state file next to the cache: ids, counts and
prompt hashes, no prompt text and no key. Two guards keep the same requests
from being paid for twice. Nothing is submitted while an earlier batch has
not been fetched. And a submission whose outcome is unknown (the connection
dropped) leaves a marker that blocks the next one until `repair` settles it.

`cancel` stops an open batch; `status` prints the state file.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

from pilot import pilot_items  # noqa: E402
from run_eval import AUDIT, FROZEN, load_items, run  # noqa: E402
from vmc.backends import CachedBackend, PendingCollector, make_backend, prompt_hash  # noqa: E402

COUNT_FIELDS = ("processing", "succeeded", "errored", "canceled", "expired")
RESULT_KINDS = ("succeeded", "errored", "canceled", "expired")


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def state_path_for(cache: str | os.PathLike) -> Path:
    p = Path(cache)
    return p.with_name(p.stem + ".batches.json")


def load_state(path) -> dict:
    path = Path(path)
    return json.loads(path.read_text()) if path.exists() else {"version": 1, "batches": []}


def save_state(path, state: dict) -> None:
    """Written whole and swapped in, so a crash cannot leave half a file. One
    request per line keeps the file readable in a diff."""
    slim, blobs = json.loads(json.dumps(state)), {}
    for i, b in enumerate(slim["batches"]):
        rows = ",\n".join(f"   {json.dumps(k)}: {json.dumps(v)}" for k, v in sorted(b["requests"].items()))
        blobs[f'"@@requests{i}@@"'] = "{\n" + rows + "\n  }"
        b["requests"] = f"@@requests{i}@@"
    text = json.dumps(slim, indent=1)
    for token, blob in blobs.items():
        text = text.replace(token, blob)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text + "\n")
    os.replace(tmp, path)


def plan(items: list[dict], cached: CachedBackend, k: int = 5, workers: int = 8) -> dict[str, dict]:
    """Every request the pipeline still needs, by cache key. Sends nothing."""
    collector = PendingCollector(cached)
    run(items, collector, k=k, workers=workers, out_path=None, progress=False)
    return collector.pending


def _total(counts) -> int:
    return sum(int(getattr(counts, f, 0) or 0) for f in COUNT_FIELDS)


def _recent(client) -> list:
    return list(client.messages.batches.list(limit=20).data)


def _inner(cached: CachedBackend):
    inner = getattr(cached, "inner", None)
    if not (hasattr(inner, "request_params") and hasattr(inner, "read_message") and hasattr(inner, "client")):
        raise SystemExit("the batch route needs the Anthropic backend, e.g. --backend anthropic:claude-sonnet-5-5")
    return inner


def submit(items, cached: CachedBackend, state_path, k=5, workers=8, max_requests=None, send=False, out=print) -> dict:
    """Plan and, with send=True, submit one batch. Returns what was planned."""
    inner, state = _inner(cached), load_state(state_path)
    waiting = [b for b in state["batches"] if not b.get("fetched")]
    if waiting:
        raise SystemExit(f"batch {waiting[0].get('id') or '(a submission of unknown outcome)'} has not been fetched yet. "
                         "Run `fetch` (or `repair`) first: submitting now could pay for the same requests twice.")
    pending = plan(items, cached, k, workers)
    keys = sorted(pending)[:max_requests] if max_requests else sorted(pending)
    info = {"needed": len(pending), "to_send": len(keys),
            "second_attempts": sum(1 for q in keys if pending[q]["sample_index"] % 100)}
    if not keys:
        out("nothing left to request: every reply the pipeline needs is in the cache")
        return info
    out(f"{len(pending)} requests are still needed; this batch holds {len(keys)} "
        f"({info['second_attempts']} of them second attempts after an invalid reply)")
    if not send:
        out("nothing was sent (add --yes to submit)")
        return info
    client = inner.client
    before = {b.id for b in _recent(client)}
    entry = {"id": None, "status": "submitting", "round": len(state["batches"]) + 1, "created": _now(),
             "n_requests": len(keys), "backend": cached.name, "config_key": cached.config_key,
             "requests": {q: [pending[q]["temperature"], pending[q]["sample_index"], prompt_hash(pending[q]["prompt"])]
                          for q in keys}}
    state["batches"].append(entry)
    save_state(state_path, state)  # the marker goes down first: from here on a blind resubmit is blocked
    requests = [{"custom_id": q, "params": inner.request_params(pending[q]["system"], pending[q]["prompt"])} for q in keys]
    try:
        batch = client.with_options(max_retries=0).messages.batches.create(requests=requests)
    except Exception as e:
        status = getattr(e, "status_code", None)
        if isinstance(status, int) and 400 <= status < 500:  # refused outright: certainly not created
            state["batches"].pop()
            save_state(state_path, state)
            raise SystemExit(f"the batch was refused; nothing was created and nothing is owed. {type(e).__name__}: {e}")
        time.sleep(5)  # no clear answer: the batch may exist all the same, so look before anything else
        try:
            new = [b for b in _recent(client) if b.id not in before and _total(b.request_counts) == len(keys)]
        except Exception:
            new = []
        if len(new) != 1:
            raise SystemExit(f"the submission failed without a clear answer ({type(e).__name__}) and {len(new)} matching new "
                             "batches were found. A marker was left in the state file. Check the Console, then run "
                             "`repair --adopt <batch id>` if the batch exists or `repair --drop` if it does not.")
        batch = new[0]
    entry.update(id=batch.id, status="submitted")
    save_state(state_path, state)
    out(f"submitted batch {batch.id} with {len(keys)} requests")
    return {**info, "batch_id": batch.id}


def _error_type(result) -> str:
    err = getattr(result, "error", None)
    return str(getattr(getattr(err, "error", None), "type", None) or getattr(err, "type", None) or "unknown")


def fetch(cached: CachedBackend, state_path, wait=False, poll=60, out=print, sleep=time.sleep) -> dict:
    """Store the answers of every finished batch in the cache. Requests that
    errored or expired are not billed and stay missing, so the next `plan`
    picks them up again under the same key."""
    inner, state = _inner(cached), load_state(state_path)
    client, summary = inner.client, {"fetched": [], "open": []}
    for entry in state["batches"]:
        if entry.get("fetched"):
            continue
        if not entry.get("id"):
            raise SystemExit("a submission of unknown outcome is on record; settle it with `repair` first")
        if (entry["backend"], entry["config_key"]) != (cached.name, cached.config_key):
            raise SystemExit(f"batch {entry['id']} was submitted for {entry['backend']} with {entry['config_key']!r}; "
                             "fetch it with the same --backend")
        while True:
            b = client.messages.batches.retrieve(entry["id"])
            if b.processing_status == "ended":
                break
            c = b.request_counts
            out(f"batch {entry['id']}: {b.processing_status}, " + ", ".join(f"{f} {getattr(c, f, 0)}" for f in COUNT_FIELDS))
            if not wait:
                break
            sleep(poll)
        if b.processing_status != "ended":
            summary["open"].append(entry["id"])
            continue
        counts, errors = dict.fromkeys(RESULT_KINDS + ("unknown_id", "already_cached"), 0), {}
        for r in client.messages.batches.results(entry["id"]):
            rq = entry["requests"].get(r.custom_id)
            if rq is None:
                counts["unknown_id"] += 1
            elif r.result.type == "succeeded":
                text, meta = inner.read_message(r.result.message)
                meta.update(via="batch", batch_id=entry["id"])
                if not cached.put_record(r.custom_id, rq[0], rq[1], rq[2], text, meta):
                    counts["already_cached"] += 1
                counts["succeeded"] += 1
            else:
                counts[r.result.type] = counts.get(r.result.type, 0) + 1
                if r.result.type == "errored":
                    errors[_error_type(r.result)] = errors.get(_error_type(r.result), 0) + 1
        counts["no_result"] = entry["n_requests"] - sum(counts[kind] for kind in RESULT_KINDS)
        entry.update(fetched=True, status="fetched", fetched_at=_now(), ended_at=str(getattr(b, "ended_at", "") or ""),
                     result_counts=counts, error_types=errors)
        save_state(state_path, state)
        out(f"batch {entry['id']}: stored {counts['succeeded'] - counts['already_cached']} replies; " +
            ", ".join(f"{kind} {n}" for kind, n in counts.items()) + (f"; error types {errors}" if errors else ""))
        summary["fetched"].append({"id": entry["id"], **counts})
    return summary


def cancel(cached: CachedBackend, state_path, out=print) -> list[str]:
    """Ask the server to stop every open batch. Requests it has not started
    are not billed. Replies it has already produced are kept: run `fetch` once
    the batch has ended to store them; the rest is planned again."""
    inner, state = _inner(cached), load_state(state_path)
    ids = [b["id"] for b in state["batches"] if not b.get("fetched") and b.get("id")]
    for bid in ids:
        out(f"batch {bid}: {inner.client.messages.batches.cancel(bid).processing_status}")
    return ids


def repair(state_path, adopt: str | None = None, drop: bool = False, out=print) -> None:
    """Settle a submission whose outcome was unknown."""
    state = load_state(state_path)
    marks = [b for b in state["batches"] if b.get("status") == "submitting"]
    if not marks:
        out("nothing to repair")
    elif adopt:
        marks[0].update(id=adopt, status="submitted")
        out(f"recorded {adopt} as the batch of round {marks[0]['round']}")
    elif drop:
        state["batches"].remove(marks[0])
        out("marker removed; the requests will be planned again")
    else:
        out(f"round {marks[0]['round']} ({marks[0]['n_requests']} requests) is marked as submitting; use --adopt ID or --drop")
        return
    save_state(state_path, state)


def status(state_path, out=print) -> None:
    state = load_state(state_path)
    if not state["batches"]:
        out("no batch on record")
    for b in state["batches"]:
        out(f"round {b['round']}: {b.get('id') or '(no id)'}  {b['status']}  {b['n_requests']} requests  "
            f"created {b['created']}  {b.get('result_counts', '')}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["plan", "submit", "fetch", "cancel", "status", "repair"])
    ap.add_argument("--backend", default="anthropic:claude-sonnet-5-5")
    ap.add_argument("--cache", required=True)
    ap.add_argument("--state", default=None, help="default: next to the cache, <cache name>.batches.json")
    ap.add_argument("--fermi-dir", default=None)
    ap.add_argument("--frozen", default=str(FROZEN))
    ap.add_argument("--audit", default=str(AUDIT))
    ap.add_argument("--holdout", default=None)
    ap.add_argument("--pilot", action="store_true", help="use the pilot questions instead of the dataset items")
    ap.add_argument("--only", default=None, help="with --pilot: comma-separated question numbers")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--max-requests", type=int, default=None, help="send at most this many in one batch")
    ap.add_argument("--yes", action="store_true", help="submit: really send (without it, submit only counts)")
    ap.add_argument("--wait", action="store_true", help="fetch: keep polling until the batch has ended")
    ap.add_argument("--poll", type=int, default=60)
    ap.add_argument("--adopt", default=None)
    ap.add_argument("--drop", action="store_true")
    a = ap.parse_args()
    state_path = a.state or state_path_for(a.cache)
    if a.cmd == "status":
        return status(state_path)
    if a.cmd == "repair":
        return repair(state_path, a.adopt, a.drop)
    cached = make_backend(a.backend, a.cache)
    if a.cmd == "fetch":
        return fetch(cached, state_path, wait=a.wait, poll=a.poll)
    if a.cmd == "cancel":
        return cancel(cached, state_path)
    if a.pilot:
        items = pilot_items([int(x) for x in a.only.split(",")] if a.only else None)
    elif a.fermi_dir:
        items = load_items(a.fermi_dir, a.frozen, a.audit, a.holdout)
    else:
        raise SystemExit("plan and submit need --fermi-dir (or --pilot)")
    submit(items, cached, state_path, k=a.k, workers=a.workers, max_requests=a.max_requests,
           send=a.cmd == "submit" and a.yes)


if __name__ == "__main__":
    main()
