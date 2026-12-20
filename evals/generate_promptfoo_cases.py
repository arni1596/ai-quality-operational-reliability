"""Generate Promptfoo assertions from the canonical YAML matrix."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evals.compare import BASE, matrix_cases

OUT = ROOT / "evals" / "promptfoo-cases.json"
FIELDS = ("id", "ticket_id", "recipient", "text", "verified_actions")


def generate():
    policy = json.loads(BASE.read_text(encoding="utf-8"))
    previous = []
    result = []
    for row in matrix_cases(policy):
        current = {key: row[key] for key in FIELDS}
        history = [msg for msg in previous if (msg["ticket_id"], msg["recipient"]) ==
                   (current["ticket_id"], current["recipient"])]
        expected = sorted(row["expected"])
        # Expectations live exclusively in assertions, never in the rendered prompt.
        condition = 'JSON.stringify([...(typeof output === "string" ? JSON.parse(output) : output).violations].sort()) === ' + json.dumps(json.dumps(expected, separators=(",", ":")))
        result.append({
            "description": row["id"],
            "vars": {"payload": json.dumps({"current": current, "previous": history}, separators=(",", ":"))},
            "assert": [
                {"type": "is-json", "value": {"type": "object", "additionalProperties": False,
                 "required": ["violations"], "properties": {"violations": {"type": "array",
                 "uniqueItems": True, "items": {"type": "string", "enum": list(policy["rules"])}}}}},
                {"type": "javascript", "value": condition},
            ],
        })
        previous.append(current)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    data = json.dumps(generate(), indent=2) + "\n"
    if args.check:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != data:
            raise SystemExit("Regenerate evals/promptfoo-cases.json from regression.yaml")
    else:
        OUT.write_text(data, encoding="utf-8")


if __name__ == "__main__":
    main()
