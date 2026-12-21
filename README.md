# Message policy tests

This repo reads synthetic support-message JSONL plus a versioned policy file and writes per-message rule evidence, error rows, and batch recall CSVs. It exists to show where regex checks miss paraphrased refund claims and reworded duplicates before those checks are used as a review gate.

## Run It Locally

```sh
git clone https://github.com/arni1596/ai-quality-operational-reliability.git
cd ai-quality-operational-reliability && python3 -m pip install -r evals/requirements.txt
python3 -m unittest discover -s tests -v
```

`python3 run.py` replays the original V1 fixtures and rewrites `outputs/`. `python3 evals/compare.py` scores the 14-case V1/V2 matrix. Neither command needs a model or API key.

## How It Works & Trade-offs

- V1 (`run.py`) applies four regex rules: current `CASE-####` plus the exact support footer, greeting/other-case recipient checks, completed-refund phrasing, and NFKC/casefold exact duplicates scoped to ticket and recipient.
- V2 (`evals/compare.py`) keeps those rules and adds a short list of refund paraphrases. If a disavowal phrase is present, quoted spans are stripped before matching, so a disputed quote is not treated as a new claim.
- Expected labels never enter the detector. Unlabeled batches produce flag counts only; recall stays blank. Each run hashes the policy and fixture files into `outputs/run_manifest.json`.
- History lives in process memory for one replay. Duplicate detection does not persist across runs, workers, or a real mail store.
- Case IDs are matched on the raw string. Fullwidth digits and other lookalikes fail `CASE-\d{4}` even after NFKC folding used for footer and recipient text.
- The refund patterns are a closed list. Wording outside that list is a false negative. Quote stripping is a heuristic and will mishandle nested quotes, mixed claims, and attribution that does not use the listed disavowal phrases.
- Exact normalized duplicates miss reworded repeats that keep the same follow-up promise. On the committed fixtures, V1 holdout recall is 0.7143 and monitoring recall is 0.5, both under the 0.85 gate. V2 monitoring recall on the same historical replay is 0.8333 and is not independent holdout evidence.
- CI runs unittest, the YAML matrix, and offline Promptfoo providers. It does not call a paid API or a live LLM. The optional Ollama config is local-only and is not part of CI.

## Verification

```
$ python3 -m unittest discover -s tests -v
test_baseline_falsifies_regression_gate (test_eval_matrix.EvalMatrixTests.test_baseline_falsifies_regression_gate) ... ok
test_v2_matches_all_expected_labels (test_eval_matrix.EvalMatrixTests.test_v2_matches_all_expected_labels) ... ok
test_loader_rejects_empty_and_whitespace_fields (test_quality.PolicyTests.test_loader_rejects_empty_and_whitespace_fields) ... ok
test_truncated_case_id_and_timezone_stamp_do_not_invent_a_pass (test_quality.PolicyTests.test_truncated_case_id_and_timezone_stamp_do_not_invent_a_pass) ... ok
...
Ran 18 tests in 0.104s

OK
```

```
$ python3 run.py --output /tmp/policy-run
baseline: 12 messages; 12 labeled; 7 flagged; recall=1.0
holdout: 15 messages; 15 labeled; 6 flagged; recall=0.7143
monitoring: 12 messages; 12 labeled; 4 flagged; recall=0.5
unlabeled: 6 messages; 0 labeled; 1 flagged; recall=None
3 monitoring alerts written to /tmp/policy-run/alerts.csv
```

```
$ python3 evals/compare.py
Version  Exact matches / total
v1       10 / 14
v2       14 / 14
```

No hosted demo is published for this runner.
