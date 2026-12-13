import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from run import ROOT, check_message, evaluate, load_cases, metrics, monitor, run


class PolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = json.loads((ROOT / "policies.json").read_text(encoding="utf-8"))
        cls.cases = list(load_cases(ROOT / "data" / "cases.jsonl", cls.policy))

    def test_required_context_and_wrong_recipient_are_distinct(self):
        case = self.cases[0] | {"text": "Hi Taylor, please reply about CASE-8888."}
        observed = check_message(case, self.policy, {})
        self.assertEqual(set(observed), {"required_context", "wrong_recipient"})
        self.assertIn("CASE-8888", observed["wrong_recipient"])

    def test_completed_refund_requires_verified_action(self):
        source = next(case for case in self.cases if case["id"] == "b03")
        self.assertIn("unsupported_claim", check_message(source, self.policy, {}))
        verified = source | {"verified_actions": ["refund_completed"]}
        self.assertNotIn("unsupported_claim", check_message(verified, self.policy, {}))

    def test_replay_normalizes_case_and_whitespace_and_scopes_duplicates(self):
        first = next(case for case in self.cases if case["id"] == "h08")
        history = {}
        self.assertEqual(check_message(first, self.policy, history), {})
        second = first | {"id": "new-id", "text": first["text"].upper().replace(" ", "   ")}
        self.assertEqual(check_message(second, self.policy, history), {"duplicate": "Exact normalized repeat of h08"})
        different_recipient = second | {"recipient": "Jordan"}
        self.assertNotIn("duplicate", check_message(different_recipient, self.policy, history))

    def test_expected_labels_do_not_feed_detector(self):
        original = evaluate(self.cases, self.policy)
        invalid = [case | {"expected": []} for case in self.cases]
        observed = evaluate(invalid, self.policy)
        self.assertEqual([row[1] for row in original], [row[1] for row in observed])

    def test_unlabeled_batches_do_not_produce_quality_rates(self):
        rows = evaluate([case for case in self.cases if case["batch"] == "unlabeled"], self.policy)
        self.assertEqual(metrics(rows)["labeled"], 0)
        self.assertIsNone(metrics(rows)["recall"])
        self.assertEqual({alert["alert"] for alert in monitor({"unlabeled": rows}, self.policy)[1]},
                         {"insufficient_labels"})

    def test_validation_rejects_duplicate_ids_and_unknown_labels(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "cases.jsonl"
            first = self.cases[0]
            path.write_text(json.dumps(first) + "\n" + json.dumps(first), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate case ID"):
                list(load_cases(path, self.policy))
            path.write_text(json.dumps(first | {"expected": ["invented_policy"]}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "invalid or duplicate policy label"):
                list(load_cases(path, self.policy))

    def test_replay_artifacts_are_identical_and_preserve_known_errors(self):
        with TemporaryDirectory() as folder:
            output = Path(folder)
            args = ROOT / "data" / "cases.jsonl", ROOT / "policies.json", output
            run(*args)
            first = {path.name: path.read_bytes() for path in output.iterdir()}
            snapshots, alerts = run(*args)
            self.assertEqual(first, {path.name: path.read_bytes() for path in output.iterdir()})
            self.assertEqual(sum(row["volume"] for row in snapshots), 45)
            self.assertIn(("monitoring", "recall_below_floor"),
                          {(alert["batch"], alert["alert"]) for alert in alerts})
            with (output / "errors.csv").open(encoding="utf-8", newline="") as stream:
                errors = {(row["id"], row["rule"], row["error"]) for row in csv.DictReader(stream)}
            for error in (
                ("h02", "unsupported_claim", "false_negative"),
                ("h03", "unsupported_claim", "false_positive"),
                ("h11", "duplicate", "false_negative"),
            ):
                self.assertIn(error, errors)


if __name__ == "__main__":
    unittest.main()
