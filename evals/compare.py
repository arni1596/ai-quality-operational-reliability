"""Replay unchanged V1 and a narrow V2 rule revision against a YAML matrix."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import sys

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from run import check_message, evaluate, load_cases, metrics  # noqa: E402

BASE = ROOT / "policies.json"
REVISION = ROOT / "evals" / "policy-v2.yaml"
MATRIX = ROOT / "evals" / "regression.yaml"

def read_yaml(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))

def check_v2(case, base, config, history):
    evidence = check_message(case, base, history)
    evidence.pop("unsupported_claim", None)
    if base["claim_approval"] in case["verified_actions"]:
        return evidence
    text = case["text"]
    # A disputed quotation is not a new claim. Preserve words outside quotes.
    if re.search(config["quotation_disavowal"], text, re.I):
        text = re.sub(r'["“][^"”]*["”]', " ", text)
    for pattern in config["claim_patterns"]:
        match = re.search(pattern, text, re.I)
        if match:
            evidence["unsupported_claim"] = "Unverified claim: " + match.group()
            break
    return evidence

def matrix_cases(base):
    rows = read_yaml(MATRIX)["cases"]
    seen = set()
    for row in rows:
        if row["id"] in seen or len(row["expected"]) != len(set(row["expected"])):
            raise ValueError("Duplicate matrix ID or expected rule")
        if set(row["expected"]) - set(base["rules"]):
            raise ValueError("Unknown expected rule")
        seen.add(row["id"])
        yield {
            **row,
            "text": row["text"] + " " + base["required_footer"],
            "batch": "regression", "recipient": "Alex",
            "verified_actions": row.get("verified_actions", []),
        }

def replay_v2(cases, base, config):
    history = {}
    return [(case, check_v2(case, base, config, history)) for case in cases]

def compare():
    base = json.loads(BASE.read_text(encoding="utf-8"))
    config = read_yaml(REVISION)
    matrix = list(matrix_cases(base))
    historical = list(load_cases(ROOT / "data" / "cases.jsonl", base))
    v1, v2 = evaluate(matrix, base), replay_v2(matrix, base, config)
    results = []
    for (case, old), (_, new) in zip(v1, v2, strict=True):
        expected = sorted(case["expected"])
        results.append({
            "id": case["id"], "expected": expected,
            "v1": sorted(old), "v2": sorted(new),
            "v1_pass": sorted(old) == expected,
            "v2_pass": sorted(new) == expected,
            "v2_evidence": new,
        })
    historical_scores = {}
    for name, rows in [("v1", evaluate(historical, base)),
                       ("v2", replay_v2(historical, base, config))]:
        historical_scores[name] = {}
        for batch in ("baseline", "holdout", "monitoring", "unlabeled"):
            historical_scores[name][batch] = metrics([r for r in rows if r[0]["batch"] == batch])
    return {
        "v1": base["version"], "v2": config["version"],
        "matrix_sha256": hashlib.sha256(MATRIX.read_bytes()).hexdigest(),
        "v2_policy_sha256": hashlib.sha256(REVISION.read_bytes()).hexdigest(),
        "v1_policy_sha256": hashlib.sha256(BASE.read_bytes()).hexdigest(),
        "totals": {v: sum(r[v + "_pass"] for r in results) for v in ("v1", "v2")},
        "cases": results,
        "historical_replay": historical_scores,
        "note": "Development fixtures and historical replay; not independent model evaluation or production evidence.",
    }

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    report = compare()
    data = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(data, encoding="utf-8")
    print("Version  Exact matches / total")
    for version, count in report["totals"].items():
        print(f"{version:7}  {count:2} / {len(report['cases'])}")
    return 0 if all(row["v2_pass"] for row in report["cases"]) else 1

if __name__ == "__main__":
    sys.exit(main())
