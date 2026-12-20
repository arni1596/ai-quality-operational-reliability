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

## Promptfoo inspection

The same 14 YAML cases drive two offline custom Python providers. The generator puts only trusted metadata and untrusted message text into the provider request; expected labels are separate assertions. Promptfoo checks the JSON schema and exact policy labels. CI verifies all 28 outputs against the native comparison, so V1's four expected assertion failures cannot hide a V2 regression or a provider crash.

```sh
pip install -r evals/requirements.txt
python evals/generate_promptfoo_cases.py --check
npx --yes promptfoo@0.128.0 eval -c promptfooconfig.yaml --no-cache --no-share
npx --yes promptfoo@0.128.0 view
```

The first evaluation intentionally has four V1 assertion failures. No paid API keys are required. The providers execute Python, **not** LLM inference.

For a separate optional model experiment, start Ollama locally, pull `qwen3:8b`, and run:

```sh
ollama pull qwen3:8b
npx --yes promptfoo@0.128.0 eval -c promptfoo-ollama.yaml --no-cache --no-share
```

That configuration compares two version-controlled prompt texts with the same assertions. It is not part of CI and no inference results are claimed. Local hardware and model download are required. See the [Promptfoo Python provider](https://www.promptfoo.dev/docs/providers/python/) and [Ollama provider](https://www.promptfoo.dev/docs/providers/ollama/) documentation.
