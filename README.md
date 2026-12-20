# Message policy tests

Can deterministic policy checks reliably flag synthetic business messages that need review?

![Holdout recall 71.4% and monitoring recall 50%, both below the 85% rollout gate](assets/study.svg)

Evaluate message text against explicit policies, compare results with authored labels and inspect the triggering evidence.

Recall fell from 71.4% in holdout to 50% in monitoring. Both batches failed the 85% rollout gate.

![Evaluation path from monitoring.csv: baseline, holdout, monitoring, and the unlabeled batch](assets/detail.svg)

```mermaid
flowchart LR
  A[Labeled fictional messages] --> B[Versioned rules]
  B --> C[Exact assertions and replay]
  C --> D[Evidence and rollout decision]
```

## V1 and V2 regression

The [versioned YAML matrix](evals/regression.yaml) tests 14 development cases; V1 passes 10 and V2 passes all 14. V2 adds narrow refund-claim patterns and disputed-quotation handling. Historical monitoring recall rises from 50.0% to 83.3%, still below the 85% rollout gate. These cases informed the revision, so the replay is not independent validation. [Compare versions and run Promptfoo](evals/README.md). The offline provider matrix compares both rule versions against each case; an optional local Ollama configuration compares actual versioned prompts separately.

```sh
pip install -r evals/requirements.txt
python evals/compare.py
python -m unittest discover -s tests -v
```

## Reproduce the original V1 study

With Python 3, run these commands from this project directory. The original replay runner uses the standard library; install the YAML dependency above for the expanded test suite.

```text
python run.py
python -m unittest discover -s tests -v
python scripts/render_figure.py
```

`render_figure.py` redraws `assets/study.svg` and `assets/detail.svg` from `outputs/monitoring.csv` and the recall gate in `outputs/alerts.csv`.

Start with [the policy definitions](policies.json) and [labeled cases](data/cases.jsonl). [The runner](run.py) writes evaluation, error, review queue, and monitoring outputs. [The regression suite](tests/test_quality.py) covers the determinism of the run and the validator's current behavior. The original seven tests preserve V1 behavior; four new tests check matrix correctness, the V1 failure gate, repeatability, and unlabeled metrics.

## Policies tested

| Policy | Evidence supplied to the evaluator |
| --- | --- |
| Required context | The expected case ID and the exact support footer |
| Correct recipient | The assigned recipient and authorized case ID |
| Supported refund claims | The outbound wording and the trusted refund status |
| Duplicate messages | The outbound wording and prior messages for the case and recipient |

The policy distinguishes a new refund promise from a denial, a condition, or a quotation. It also treats repetitions without new information as duplicates. Those distinctions matter when interpreting rule failures and deciding which cases to send for human review.

## Results and operational response

The run covers 45 messages, with authors' expected labels on 39. A message counts as a positive when it violates at least one policy. Per-policy metrics reveal cases where a message was flagged for the wrong reason. [Evaluation metrics](outputs/evaluation.csv)

| Batch | Labeled messages | True positives | False positives | False negatives | Recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline | 12 | 7 | 0 | 0 | 100.0% |
| Holdout | 15 | 5 | 1 | 2 | 71.4% |
| Monitoring | 12 | 3 | 1 | 3 | 50.0% |

The rules missed paraphrased refund promises and reworded duplicate messages. Two replies were flagged for quoting refund language they explicitly disputed. Prioritize these patterns in human review and add regression fixtures before expanding automated use. [Error analysis with text and label rationales](outputs/errors.csv)

The holdout and monitoring batches both fall below the configured 85% recall floor. The six-message unlabeled batch raises a separate label-coverage alert. Its flag rate is observable, but precision and recall require adjudication. The queue retains flagged cases and a deterministic sample of messages that passed the rules. [Monitoring](outputs/monitoring.csv) · [Alerts](outputs/alerts.csv) · [Review queue](outputs/review_queue.csv)

Each run writes the policy version and the hashes of the policy and fixtures. Compare manifests before comparing results across runs. [Run manifest](outputs/run_manifest.json)

## Scope

The benchmark covers the documented rules on synthetic examples. Production use would require additional reviewed examples and a team-owned decision process for cases escalated to review.

## Contribution and data disclosure

Ishani Talukder selected the business question, defined the deliverables, and approved this release. AI assistants helped implement and document the project, execute checks, and verify outputs. The synthetic data and scenarios do not represent Salesforce or any employer.

## Operational decision

Hold rollout while shifted-batch recall remains below the 85% gate. False negatives can allow a policy violation to go unreviewed; false positives consume reviewer capacity. Route uncertain cases to a person, review missed patterns by policy and rerun the same labeled regression and holdout sets before reconsidering the release.
