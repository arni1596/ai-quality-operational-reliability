"""Fail closed unless every expected Promptfoo result is present and correct."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
native = json.loads((ROOT / "evals/results.json").read_text())
expected = {(label, row["id"]): (row[version], row[version + "_pass"])
            for row in native["cases"]
            for label, version in (("V1", "v1"), ("V2", "v2"))}
artifact = json.loads(Path(sys.argv[1]).read_text())
observed = {}
for row in artifact["results"]["results"]:
    key = (row["provider"]["label"], row["testCase"]["description"])
    if key in observed:
        raise SystemExit(f"Duplicate result: {key}")
    if row.get("failureReason") == 2 or row.get("response", {}).get("error"):
        raise SystemExit(f"Provider execution error: {key}")
    raw = row["response"]["output"]
    value = json.loads(raw) if isinstance(raw, str) else raw
    observed[key] = (sorted(value["violations"]), row["success"])
if observed != expected:
    raise SystemExit(f"Matrix differs from verified native results: {observed}")
print(f"Verified {len(observed)} provider/case results; V1 misses reproduced, V2 passed all.")
