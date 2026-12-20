# Message policy tests

## What it does

Evaluates fictional outbound support messages against explicit policies and compares flags with reviewed labels. Reports missed violations, review queues and rollout gates.

## Quickstart

```sh
python -m pip install -r evals/requirements.txt
python run.py && python evals/compare.py
python -m unittest discover -s tests -v
```

## Architecture & trade-offs

Versioned rules check context, recipient, refund claims and duplicate messages. Development fixtures informed V2, so replay is not independent validation; the unlabeled batch has no measurable recall. No external model or credentials are required for offline rules. [Evaluation matrix](evals/regression.yaml) · [Optional prompt evaluation](evals/README.md).

## Live demo / proof

[Monitoring](outputs/monitoring.csv) · [Errors](outputs/errors.csv) · [Manifest](outputs/run_manifest.json). V1 holdout recall was 71.4%, monitoring recall 50%, below the 85% gate; revised replay reached 83.3% on the same monitoring batch.
