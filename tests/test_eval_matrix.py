import unittest

from evals.compare import compare


class EvalMatrixTests(unittest.TestCase):
    def test_v2_matches_all_expected_labels(self):
        report = compare()
        for row in report["cases"]:
            with self.subTest(id=row["id"]):
                self.assertEqual(row["expected"], row["v2"])

    def test_baseline_falsifies_regression_gate(self):
        report = compare()
        failed = {row["id"] for row in report["cases"] if not row["v1_pass"]}
        self.assertTrue({"qa01", "qa02", "qa03", "qa12"} <= failed)
        self.assertLess(report["totals"]["v1"], len(report["cases"]))

    def test_no_unlabeled_quality_metrics(self):
        report = compare()
        self.assertIsNone(report["historical_replay"]["v2"]["unlabeled"]["recall"])

    def test_replay_is_deterministic(self):
        self.assertEqual(compare(), compare())
