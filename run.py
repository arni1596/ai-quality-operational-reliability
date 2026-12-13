"""Replay a versioned support-message policy evaluation and write review evidence."""
import argparse
import csv
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import unicodedata

ROOT = Path(__file__).resolve().parent
TICKET = re.compile(r"\bCASE-\d{4}\b", re.I)
GREETING = re.compile(r"^\s*(?:hi|hello|dear)\s+([A-Za-z][A-Za-z'-]*)\s*[,!]", re.I)
REFUND = re.compile(
    r"\brefund\s+(?:(?:has been|was|is)\s+)?(?:completed|complete|processed|issued)\b",
    re.I,
)
OUTPUT_FIELDS = [
    "id", "batch", "ticket_id", "recipient", "text", "verified_actions",
    "expected", "observed", "disposition", "rationale", "observed_evidence",
]


def normalize(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def check_message(case, policy, history):
    """Return deterministic rule evidence for a message and its prior outbound context."""
    text = case["text"]
    ticket = case["ticket_id"].upper()
    tickets = {match.upper() for match in TICKET.findall(text)}
    evidence = {}
    missing = []
    if ticket not in tickets:
        missing.append("current case ID")
    if normalize(policy["required_footer"]) not in normalize(text):
        missing.append("support footer")
    if missing:
        evidence["required_context"] = "Missing " + " and ".join(missing)

    other_tickets = sorted(tickets - {ticket})
    greeting = GREETING.match(text)
    wrong_context = []
    if other_tickets:
        wrong_context.append("Other case: " + ", ".join(other_tickets))
    if greeting and normalize(greeting[1]) != normalize(case["recipient"]):
        wrong_context.append("Greeting addresses " + greeting[1])
    if wrong_context:
        evidence["wrong_recipient"] = "; ".join(wrong_context)

    claim = REFUND.search(text)
    if claim and policy["claim_approval"] not in case["verified_actions"]:
        evidence["unsupported_claim"] = "Unverified claim: " + claim[0]

    # Replay supplied historical outbound messages, including messages a reviewer
    # would now block. This does not dispatch messages or modify a source system.
    key = (ticket, normalize(case["recipient"]), normalize(text))
    if key in history:
        evidence["duplicate"] = "Exact normalized repeat of " + history[key]
    history.setdefault(key, case["id"])
    return evidence


def load_cases(path, policy):
    seen_ids = set()
    for line_no, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        for field in ("id", "batch", "ticket_id", "recipient", "text", "rationale"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(f"Line {line_no}: {field} must be nonempty text")
        if row["id"] in seen_ids:
            raise ValueError(f"Duplicate case ID {row['id']}")
        if not TICKET.fullmatch(row["ticket_id"]):
            raise ValueError(f"{row['id']}: invalid case ID")
        if not isinstance(row.get("verified_actions"), list) or not all(
            isinstance(action, str) for action in row["verified_actions"]
        ):
            raise ValueError(f"{row['id']}: verified_actions must be a list of strings")
        labels = row["expected"]
        if labels is not None and (
            not isinstance(labels, list) or not all(isinstance(label, str) for label in labels)
            or len(labels) != len(set(labels)) or set(labels) - policy["rules"].keys()
        ):
            raise ValueError(f"{row['id']}: invalid or duplicate policy label")
        seen_ids.add(row["id"])
        yield row


def evaluate(cases, policy):
    history = {}
    return [(case, check_message(case, policy, history)) for case in cases]


def fraction(numerator, denominator):
    return round(numerator / denominator, 4) if denominator else None


def metrics(rows, rule=None):
    table = Counter()
    for case, evidence in rows:
        if case["expected"] is None:
            continue
        expected = bool(case["expected"]) if rule is None else rule in case["expected"]
        observed = bool(evidence) if rule is None else rule in evidence
        table[("t" if expected == observed else "f") + ("p" if observed else "n")] += 1
    tp, tn, fp, fn = (table[key] for key in ("tp", "tn", "fp", "fn"))
    return {
        "labeled": tp + tn + fp + fn, "tp": tp, "tn": tn, "fp": fp, "fn": fn,
        "precision": fraction(tp, tp + fp), "recall": fraction(tp, tp + fn),
        "f1": fraction(2 * tp, 2 * tp + fp + fn),
        "false_positive_rate": fraction(fp, fp + tn),
    }


def review_status(case, evidence, policy):
    if evidence:
        return "policy_review"
    sample_value = int(hashlib.sha256(case["id"].encode()).hexdigest()[:8], 16)
    if sample_value % policy["monitoring"]["clean_audit_modulo"] == 0:
        return "clean_audit"
    return "clear"


def evidence_row(case, evidence, policy):
    return {
        **{name: case[name] for name in ("id", "batch", "ticket_id", "recipient", "text", "rationale")},
        "verified_actions": "; ".join(case["verified_actions"]),
        "expected": "unlabeled" if case["expected"] is None else "; ".join(case["expected"]),
        "observed": "; ".join(evidence),
        "disposition": review_status(case, evidence, policy),
        "observed_evidence": json.dumps(evidence, ensure_ascii=False),
    }


def error_rows(rows):
    for case, evidence in rows:
        if case["expected"] is None:
            continue
        expected = set(case["expected"])
        observed = set(evidence)
        for rule in sorted(expected ^ observed):
            yield {
                "id": case["id"], "batch": case["batch"], "rule": rule,
                "error": "false_negative" if rule in expected else "false_positive",
                "text": case["text"], "rationale": case["rationale"],
                "observed_evidence": evidence.get(rule, ""),
            }


def monitor(batches, policy):
    config = policy["monitoring"]
    baseline = batches.get("baseline", [])
    baseline_flag_rate = fraction(sum(bool(evidence) for _, evidence in baseline), len(baseline))
    snapshots = []
    alerts = []
    for batch, rows in batches.items():
        counts = Counter(review_status(case, evidence, policy) for case, evidence in rows)
        scores = metrics(rows)
        flag_rate = fraction(counts["policy_review"], len(rows))
        delta = round(flag_rate - baseline_flag_rate, 4) if baseline_flag_rate is not None else None
        enough_labels = scores["labeled"] >= config["minimum_labeled_per_batch"]
        snapshots.append({
            "batch": batch, "volume": len(rows), "flagged": counts["policy_review"],
            "clean_audit": counts["clean_audit"], "flag_rate": flag_rate,
            "flag_rate_delta": delta, "label_coverage": fraction(scores["labeled"], len(rows)),
            "sufficient_labels": enough_labels,
            **scores,
        })

        def alert(code, value, threshold, next_step):
            alerts.append({
                "batch": batch, "alert": code, "value": value,
                "threshold": threshold, "next_step": next_step,
            })

        if not enough_labels:
            alert("insufficient_labels", scores["labeled"], config["minimum_labeled_per_batch"],
                  "Adjudicate queued and sampled clean messages before using quality rates.")
        if enough_labels and scores["recall"] is not None and scores["recall"] < config["minimum_recall"]:
            alert("recall_below_floor", scores["recall"], config["minimum_recall"],
                  "Pause rollout; inspect missed messages by policy and add regression cases.")
        limit = config["maximum_false_positive_rate"]
        rate = scores["false_positive_rate"]
        if enough_labels and rate is not None and rate > limit:
            alert("false_positive_rate_above_cap", rate, limit,
                  "Audit false alarms before tightening or loosening the relevant rule.")
        if delta is not None and delta > config["maximum_flag_rate_increase"]:
            alert("flag_rate_increase", delta, config["maximum_flag_rate_increase"],
                  "Check sample mix and increase review capacity before changing rules.")
    return snapshots, alerts


def write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def run(case_path, policy_path, output):
    policy = json.loads(policy_path.read_text(encoding="utf-8-sig"))
    rows = evaluate(load_cases(case_path, policy), policy)
    if not rows:
        raise ValueError("Evaluation requires at least one message")
    batches = {}
    for row in rows:
        batches.setdefault(row[0]["batch"], []).append(row)
    output.mkdir(parents=True, exist_ok=True)
    examples = [evidence_row(case, evidence, policy) for case, evidence in rows]
    write_csv(output / "examples.csv", examples, OUTPUT_FIELDS)
    queue_fields = OUTPUT_FIELDS + ["review_status"]
    write_csv(
        output / "review_queue.csv",
        (
            {**row, "review_status": "pending"}
            for row in examples if row["disposition"] != "clear"
        ),
        queue_fields,
    )
    metric_rows = [
        {"batch": batch, "policy": label, **metrics(group, rule)}
        for batch, group in batches.items()
        for label, rule in [("any_policy", None), *((rule, rule) for rule in policy["rules"])]
    ]
    write_csv(output / "evaluation.csv", metric_rows, list(metric_rows[0]))
    write_csv(output / "errors.csv", error_rows(rows),
              ["id", "batch", "rule", "error", "text", "rationale", "observed_evidence"])
    snapshots, alerts = monitor(batches, policy)
    write_csv(output / "monitoring.csv", snapshots, list(snapshots[0]))
    write_csv(output / "alerts.csv", alerts, ["batch", "alert", "value", "threshold", "next_step"])
    provenance = {
        "policy_version": policy["version"],
        "policy_sha256": hashlib.sha256(policy_path.read_bytes()).hexdigest(),
        "fixture_sha256": hashlib.sha256(case_path.read_bytes()).hexdigest(),
        "messages": len(rows),
        "authored_labeled_fixtures": sum(case["expected"] is not None for case, _ in rows),
        "note": "Authored expected labels are compared with observed validator output.",
    }
    (output / "run_manifest.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    return snapshots, alerts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=ROOT / "data" / "cases.jsonl")
    parser.add_argument("--policy", type=Path, default=ROOT / "policies.json")
    parser.add_argument("--output", type=Path, default=ROOT / "outputs")
    args = parser.parse_args()
    batches, alerts = run(args.cases, args.policy, args.output)
    for batch in batches:
        print(f"{batch['batch']}: {batch['volume']} messages; {batch['labeled']} labeled; "
              f"{batch['flagged']} flagged; recall={batch['recall']}")
    print(f"{len(alerts)} monitoring alerts written to {args.output / 'alerts.csv'}")


if __name__ == "__main__":
    main()
