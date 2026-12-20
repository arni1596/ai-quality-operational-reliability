# Refund claims: V1 vs V2

Version 1 used one regex for completed refunds. It missed paraphrases and treated disputed quotations as new claims. V2 changes only that rule: its versioned YAML lists specific paraphrases and a disavowal condition for quoted language. Exact duplicate detection and the original V1 implementation remain unchanged.

```sh
pip install -r evals/requirements.txt
python evals/compare.py
python -m unittest discover -s tests -v
```

| Evaluation | V1 | V2 |
| --- | ---: | ---: |
| Development matrix exact matches | 10/14 | 14/14 |
| Historical holdout recall | 71.4% | 85.7% |
| Historical monitoring recall | 50.0% | 83.3% |

The last two rows are retrospective replays of examples that informed the revision; they are **not independent holdout evidence**. The monitoring recall remains below the 85% rollout gate. The two known paraphrased duplicate failures remain. Quote disavowal is still a heuristic; complex attribution, mixed claims and unsupported paraphrases need independent evaluation.

[Matrix](regression.yaml) · [V2 rule definitions](policy-v2.yaml) · [Case-level differences and rule evidence](results.json)

This is a deterministic evaluator, not LLM inference; no model, paid API, hallucination detection benchmark, or token-cost measurement is claimed. A separately versioned LLM prompt and model-backed eval would be a future independent experiment.
