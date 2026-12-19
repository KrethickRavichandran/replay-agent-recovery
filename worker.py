"""Trusted workflow executed identically in every branch. No third-party packages."""
import copy
import hashlib
import json
from pathlib import Path

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)

def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()

def corrupt(rows, fault):
    out = copy.deepcopy(rows)
    if fault in ("mixed", "duplicate"):
        out.append(copy.deepcopy(out[0]))
    if fault in ("mixed", "amount"):
        out[1]["cents"] += 1500
    return out

def verify(rows, checkpoint):
    expected = {r["id"]: r["cents"] for r in checkpoint}
    counts = {}
    actual = {}
    for row in rows:
        counts[row["id"]] = counts.get(row["id"], 0) + 1
        actual[row["id"]] = row["cents"]
    checks = [
        {"name":"Exactly one row per invoice", "passed": len(rows) == len(expected) and all(n == 1 for n in counts.values())},
        {"name":"No missing or unknown invoices", "passed": set(actual) == set(expected)},
        {"name":"Every amount matches source", "passed": actual == expected and all(r["cents"] == expected.get(r["id"]) for r in rows)},
        {"name":"Ledger total preserved", "passed":sum(r["cents"] for r in rows) == sum(expected.values())},
    ]
    return checks

def execute(payload):
    # A real file-based restoration inside the runner's independent directory.
    checkpoint_file = Path("replay-checkpoint.json")
    checkpoint_file.write_text(canonical(payload["rows"]), encoding="utf-8")
    checkpoint = json.loads(checkpoint_file.read_text(encoding="utf-8"))
    restored_hash = digest(checkpoint)
    if restored_hash != payload["checkpoint_hash"]:
        raise ValueError("Checkpoint integrity verification failed")
    work = copy.deepcopy(payload["observed"]) if "observed" in payload else corrupt(checkpoint, payload["fault"])
    strategy = payload["strategy"]
    if strategy == "deduplicate":
        work = list({row["id"]: row for row in work}.values())
    elif strategy == "reconcile":
        # Reconcile the retried export with the authoritative checkpoint.
        expected = {row["id"]: row for row in checkpoint}
        recovered = {}
        for row in work:
            if row["id"] in expected:
                recovered[row["id"]] = copy.deepcopy(expected[row["id"]])
        for key, row in expected.items():
            recovered.setdefault(key, copy.deepcopy(row))
        work = [recovered[row["id"]] for row in checkpoint]
    elif strategy != "retry":
        raise ValueError("Unrecognized strategy")
    artifact = Path("replay-ledger.json")
    artifact.write_text(canonical(work), encoding="utf-8")
    result = json.loads(artifact.read_text(encoding="utf-8"))
    checks = verify(result, checkpoint)
    return {"strategy": strategy, "checkpoint_hash":restored_hash, "output_hash":digest(result),
            "checks":checks, "passed":all(c["passed"] for c in checks), "rows": result,
            "total_cents":sum(row["cents"] for row in result), "row_count":len(result)}

if __name__ == "__main__":
    import sys
    print("REPLAY_RESULT:"+canonical(execute(json.load(sys.stdin))))
