import json
import unittest

from evals.compare import compare
from evals.generate_promptfoo_cases import generate
from evals.provider import call_v1, call_v2


class TestProvider(unittest.TestCase):
    def test_provider_replays_every_case(self):
        expected = {r["id"]: r for r in compare()["cases"]}
        for test in generate():
            for version, provider in (("v1", call_v1), ("v2", call_v2)):
                with self.subTest(case=test["description"], version=version):
                    payload = test["vars"]["payload"]
                    self.assertNotIn('expected', json.loads(payload)["current"])
                    actual = json.loads(provider(payload, {}, {})["output"])
                    self.assertEqual(actual["violations"], expected[test["description"]][version])

    def test_reject_labels_as_provider_input(self):
        payload = json.loads(generate()[0]["vars"]["payload"])
        payload["current"]["expected"] = []
        with self.assertRaises(ValueError):
            call_v2(json.dumps(payload), {}, {})

    def test_reject_truncated_provider_payload(self):
        with self.assertRaises(json.JSONDecodeError):
            call_v2('{"current":{"id":"ops-4412-trunc-2026-11-02T18:44:11.003-05:00"', {}, {})
        payload = json.loads(generate()[0]["vars"]["payload"])
        payload["current"]["text"] = ""
        result = json.loads(call_v2(json.dumps(payload), {}, {})["output"])
        self.assertIn("required_context", result["violations"])
