import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from run import ROOT, check_message, evaluate, load_cases, metrics, monitor, run

FOOTER = "Reply to this message if you need help."


def support_case(**overrides):
    row = {
        "id": "ops-4412-ack-2026-11-02T18:44:11.003-05:00",
        "batch": "holdout",
        "ticket_id": "CASE-4412",
        "recipient": "Nandakumar",
        "text": f"Hi Nandakumar, for CASE-4412: Payment review is still open. {FOOTER}",
        "verified_actions": [],
        "expected": [],
        "rationale": "Authored fixture for loader and matcher edge cases.",
    }
    row.update(overrides)
    return row


class PolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = json.loads((ROOT / "policies.json").read_text(encoding="utf-8"))
        cls.cases = list(load_cases(ROOT / "data" / "cases.jsonl", cls.policy))

    def test_required_context_and_wrong_recipient_are_distinct(self):
        case = self.cases[0] | {
            "text": "Hi Taylor Okonkwo, please reply about CASE-8888 — thread truncated mid-send."
        }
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
        second = first | {
            "id": "h08-resend-2026-03-14T14:02:11Z",
            "text": first["text"].upper().replace(" ", "   "),
        }
        self.assertEqual(
            check_message(second, self.policy, history),
            {"duplicate": "Exact normalized repeat of h08"},
        )
        different_recipient = second | {"recipient": "Jordan Hale"}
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
            first = support_case()
            path.write_text(json.dumps(first) + "\n" + json.dumps(first), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate case ID"):
                list(load_cases(path, self.policy))
            path.write_text(json.dumps(first | {"expected": ["invented_policy"]}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "invalid or duplicate policy label"):
                list(load_cases(path, self.policy))

    def test_loader_rejects_empty_and_whitespace_fields(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "cases.jsonl"
            path.write_text(json.dumps(support_case(text="")), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "text must be nonempty text"):
                list(load_cases(path, self.policy))
            path.write_text(json.dumps(support_case(recipient="   ")), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "recipient must be nonempty text"):
                list(load_cases(path, self.policy))
            path.write_text(json.dumps(support_case(id="")), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "id must be nonempty text"):
                list(load_cases(path, self.policy))

    def test_loader_accepts_utf8_bom_and_mixed_punctuation(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "cases.jsonl"
            row = support_case(
                id="ops-4412-bom-2026-11-02T18:44:11.003-05:00",
                text=(
                    "Hi Nandakumar, for CASE-4412: Customer wrote “refund completed” "
                    f"— we have not confirmed that. {FOOTER}"
                ),
                rationale="BOM plus curly quotes from a pasted mailbox export.",
            )
            path.write_bytes(b"\xef\xbb\xbf" + (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8"))
            loaded = list(load_cases(path, self.policy))
            self.assertEqual(loaded[0]["id"], row["id"])
            observed = check_message(loaded[0], self.policy, {})
            self.assertEqual(set(observed), {"unsupported_claim"})

    def test_truncated_case_id_and_timezone_stamp_do_not_invent_a_pass(self):
        truncated = support_case(
            id="ops-4412-trunc-2026-11-02T18:44:11.003-05:00",
            text="Hi Nandakumar, for CASE-44",
        )
        observed = check_message(truncated, self.policy, {})
        self.assertIn("required_context", observed)
        stamped = support_case(
            id="ops-4412-tz-2026-11-02T18:44:11.003-05:00",
            text=(
                "Hi Nandakumar, for CASE-4412: Status as of "
                f"2026-11-02T18:44:11.003-05:00 / 2026-11-02T23:44:11Z. {FOOTER}"
            ),
        )
        self.assertEqual(check_message(stamped, self.policy, {}), {})

    def test_fullwidth_case_digits_are_not_folded_by_ticket_regex(self):
        # Ticket matching runs on the raw string; NFKC is applied later to footer/recipient text.
        case = support_case(
            id="ops-4412-fullwidth-2026-11-02T18:44:11.003-05:00",
            ticket_id="CASE-4412",
            text=f"Hi Nandakumar, for CASE-４４１２: Payment review is still open. {FOOTER}",
        )
        observed = check_message(case, self.policy, {})
        self.assertIn("required_context", observed)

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
