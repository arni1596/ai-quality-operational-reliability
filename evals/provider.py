"""Promptfoo custom providers; no model calls, network access, or labels as input."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evals.compare import BASE, REVISION, check_v2, read_yaml
from run import check_message


def _evaluate(prompt, version):
    base = json.loads(BASE.read_text(encoding="utf-8"))
    config = read_yaml(REVISION)
    payload = json.loads(prompt)
    if set(payload) != {"current", "previous"}:
        raise ValueError("Expected current and previous messages")
    fields = {"id", "ticket_id", "recipient", "text", "verified_actions"}
    messages = [*payload["previous"], payload["current"]]
    if any(set(message) != fields for message in messages):
        raise ValueError("Unexpected input fields")
    history = {}
    for message in messages:
        if version == "v1":
            evidence = check_message(message, base, history)
        else:
            evidence = check_v2(message, base, config, history)
    return {"output": json.dumps({"violations": sorted(evidence)}, separators=(",", ":")),
            "metadata": {"rule_version": base["version"] if version == "v1" else config["version"],
                         "evidence": evidence}}


def call_v1(prompt, options, context):
    return _evaluate(prompt, "v1")


def call_v2(prompt, options, context):
    return _evaluate(prompt, "v2")
