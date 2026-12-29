# Mutation audit and release regression

## Mutation audit

Mutation testing evaluates your **assertions**, not the general quality of your model. DocTestKit calls the selected adapter once per requested case and validates the original result. It then introduces one fault at a time into clean outputs:

- dropping a required field
- corrupting an extracted value (including the explicit-null case)
- removing a citation
- changing a cited page to an invalid page
- replacing a quote with fabricated evidence
- adding an unexpected field or citation to a missing value
- swapping same-valued but contextually incorrect citations where applicable

A variant is detected when at least one deterministic assertion fails. Failing original cases are skipped and reported; an audit with skipped baselines is not a successful audit. Only the attempted faults count toward the detection rate. The limit (default 500) bounds work and is disclosed when reached.

```bash
doctestkit mutate demo-suite/suite.json --adapter baseline --out reports/mutation
```

The release candidate detected 273/273 attempted mutants on the advanced+scan synthetic pack. This is not proof of detection of every possible error.

## Regression gate

Create two individual run JSON reports with identical selected cases, declarations and PDF bytes. DocTestKit computes SHA-256 fingerprints of those inputs. Different fixtures or selections require a new baseline; pre-0.2 reports do not contain the necessary fingerprint and must be recreated.

```bash
doctestkit run demo-suite/suite.json --adapter baseline --out reports/before
doctestkit run demo-suite/suite.json --adapter python:my_pipeline:extract --out reports/after
doctestkit regress reports/before/report.json reports/after/report.json --require-clean --max-p95-ms 1000 --out reports/gate
```

The gate reports changed cases, field outcomes and newly failing / recovered checks. Counts are **assertion-level changes**, not counts of distinct bugs. No-new-failure gating allows existing failure debt unless `--require-clean` is set. An optional absolute adapter p95 budget fails if the nearest-rank recorded p95 exceeds the budget. For meaningful latency comparisons, use controlled runs and more representative samples; timing excludes parsing and OCR.

Use the gate command as a CI step. Exit code 1 blocks a release when the gate fails; code 2 means configuration or I/O error. HTML, JSON and CSV summaries are generated for both mutation audits and regressions.
