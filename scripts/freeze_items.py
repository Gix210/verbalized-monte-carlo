"""Build the frozen item list from the two audit stages.

    python scripts/freeze_items.py            # writes data/frozen_items.json

Rules, fixed before any forecast was collected:
1. Stage 1 (data/fermi_audit.json): keep items whose stated answer agrees with
   its own program within 10x and whose program has at least two facts.
2. Repeated questions: the raw dataset repeats 97 questions, 76 of them in
   both the official train/val and the official test files. Each distinct
   question is kept once. If it occurs in the test file, the test copy is
   kept, so no test question can also sit in the calibration split.
3. Stage 2 (data/label_audit_stage2.json): drop questions flagged `bad_label`
   (stated answer wrong by 10x or more for an identifiable reason) or
   `ill_posed` (no answer can be right). `suspect` questions stay and are
   marked, so a sensitivity analysis can leave them out.
4. Official train+val -> calibration, official test -> test. Every remaining
   item is used; nothing is sampled.

The output holds ids and flags only. Question text and answers are re-read
from the raw dataset when the eval runs.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPLIT_ORDER = {"train": 0, "val": 1, "test": 2}


def _key(item_id: str):
    split, idx = item_id.split(":")
    return SPLIT_ORDER[split], int(idx)


def representatives(audit: list[dict]) -> dict[str, list[str]]:
    """Map each kept representative id to all ids that share its question."""
    groups: dict[str, list[str]] = {}
    for r in sorted(audit, key=lambda r: _key(r["id"])):
        if r["status"] == "consistent" and r["kind"] == "decomposable":
            groups.setdefault(r["qhash"], []).append(r["id"])
    out = {}
    for ids in groups.values():
        test = [i for i in ids if i.startswith("test")]
        out[(test or ids)[0]] = ids
    return out


def build(audit_path: Path, stage2_path: Path) -> dict:
    audit = json.loads(audit_path.read_text())
    stage2 = {r["id"]: r for r in json.loads(stage2_path.read_text())}
    reps = representatives(audit)
    missing = sorted(set(reps) - set(stage2), key=_key)
    if missing:
        raise SystemExit(f"{len(missing)} questions have no stage-2 flag, e.g. {missing[:5]}")
    items = []
    for rep in sorted(reps, key=_key):
        flag = stage2[rep]["flag"]
        if flag in ("ok", "suspect"):
            items.append({"id": rep, "split": "test" if rep.startswith("test") else "calibration",
                          "suspect": flag == "suspect"})
    ids = [i["id"] for i in items]
    n = lambda split, **kw: sum(i["split"] == split and all(i[k] == v for k, v in kw.items()) for i in items)
    meta = {
        "version": 1,
        "rule": "stage-1 consistent and decomposable; one copy per distinct question (test copy if any); "
                "stage-2 flag ok or suspect; official train+val -> calibration, test -> test; no sampling",
        "stage1_eligible_items": sum(len(v) for v in reps.values()),
        "distinct_questions": len(reps),
        "dropped_stage2": {f: sum(stage2[r]["flag"] == f for r in reps) for f in ("bad_label", "ill_posed")},
        "n_calibration": n("calibration"), "n_test": n("test"),
        "n_suspect": {"calibration": n("calibration", suspect=True), "test": n("test", suspect=True)},
        "ids_sha256": hashlib.sha256(json.dumps(ids).encode()).hexdigest(),
    }
    return {"meta": meta, "items": items}


def main():
    out = build(ROOT / "data/fermi_audit.json", ROOT / "data/label_audit_stage2.json")
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data/frozen_items.json"
    path.write_text(json.dumps(out, indent=1))
    print(json.dumps(out["meta"], indent=1))


if __name__ == "__main__":
    main()
