# DocTestKit

**Test the document, the extraction, and the evidence.**

DocTestKit is a local-first developer toolkit for finding regressions in document AI and structured extraction systems. Run deterministic tests against synthetic or custom PDF fixtures, inspect evidence, compare adapters, inject failures, and enforce release gates—all without requiring a hosted service.

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Version](https://img.shields.io/badge/release-0.2.0-blue)](CHANGELOG.md)

## What makes it useful?

A pipeline can return valid JSON while misreading a number, inventing missing information, using an outdated revision, or citing an unrelated sentence on the correct page. A single accuracy score rarely tells you which things broke.

DocTestKit checks **values, source provenance, document integrity and cross-field consistency** separately, then reports exactly which assertions changed.

| Feature | What it does |
|---|---|
| Local Workbench | Run and compare adapters, search cases, inspect PDFs, review history and export reports |
| Fixture packs | Classic six-case pack; advanced 15-case pack; optional scanned invoice and deliberately truncated PDF |
| Local OCR (optional) | Uses PDFium + Tesseract for image-only pages, without uploading the PDF |
| Source verification | Document/page targets, alternative accepted citations, quote provenance, literal values and required context |
| Cross-field rules | Reconcile totals, date order, amount ordering, equal/different identifiers |
| Mutation audit | Inject single-fault variants into real extracted results to test failure detection; no repeated model calls |
| Regression gates | Compare stored runs with matching input fingerprints and optional absolute p95 latency limit |
| Reports | Standalone HTML, JSON, JUnit XML and spreadsheet-safe CSV; values hidden by default |
| Adapters | Offline reference, intentionally faulty extractor, exported JSON, trusted Python functions, opt-in OpenAI |
| CI | Automated Python tests, build checks, optional OCR and real-browser smoke workflow |

## Get started

Install from this source checkout. A public package index release is not yet presumed.

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows: .\.venv\Scripts\Activate.ps1
python -m pip install .
```

For Windows instructions without activating a shell environment, see [START_HERE.md](START_HERE.md).

### 1. Workbench (recommended)

```bash
doctestkit serve --open
```

Open the printed loopback URL (default `http://127.0.0.1:8765`). The Workbench creates an advanced synthetic suite in `.doctestkit/demo-suite` on first use. Select **baseline** and Run evaluation, compare it with **demo-bad**, or run a mutation audit. History persists locally under `.doctestkit/history`.

To inspect your own suite and registered adapter:

```bash
python -m doctestkit serve my-suite/suite.json --workspace my-workspace --adapter python:examples.custom_adapter:extract --open
```

The custom module must be importable. Only explicitly registered adapters can be invoked in the UI. Do not expose the loopback server through public tunnels.

### 2. CLI testing

```bash
doctestkit init demo-suite --profile advanced
doctestkit run demo-suite/suite.json --out reports/baseline
doctestkit run demo-suite/suite.json --adapter demo-bad --out reports/candidate
doctestkit compare demo-suite/suite.json --adapter baseline --adapter demo-bad --out reports/comparison
doctestkit mutate demo-suite/suite.json --out reports/mutation
doctestkit regress reports/baseline/report.json reports/candidate/report.json --require-clean --out reports/regression
```

The intentionally faulty adapter, comparison containing it, and resulting regression gate exit **1**. This is expected.

Open each generated report.html for the detailed results. A regression report counts case, field and check changes; several changes can arise from one underlying fault. The baseline adapter is fixture-specific, not a general-purpose PDF extraction model.

### 3. Local OCR

Install the optional Python dependencies and a trusted local Tesseract OCR installation with the English language data available on your PATH.

```bash
python -m pip install ".[ocr]"
tesseract --version
doctestkit init scanned-suite --profile advanced --include-scan
doctestkit run scanned-suite/suite.json --ocr --out reports/ocr
doctestkit serve scanned-suite/suite.json --workspace scanned-workbench --ocr --open
```

OCR auto-falls back only for pages with no extractable text. Use `--ocr-language eng+urd` only if the corresponding Tesseract language files are installed. OCR verification is against locally recognized text and can still contain recognition errors.

## Example result from your pipeline

```json
{
  "fields": {
    "order_id": {
      "value": "DTK-ORDER-44",
      "citation": {
        "document_id": "delivery",
        "page": 1,
        "quote": "Order ID: DTK-ORDER-44"
      }
    }
  }
}
```

Every declared field must have a result; absent data returns `{"value":null,"citation":null}`.

```python
from doctestkit import run_suite
from examples.custom_adapter import extract

report = run_suite("demo-suite/suite.json", extract, adapter_name="my-pipeline")
print(report["summary"])
assert report["passed"]
```

Use a local export from any framework with `--adapter json:RESULT_DIRECTORY`. The directory must contain one result JSON per case ID. See [adapter contract](docs/adapters.md).

## Optional AI model comparison

The optional OpenAI Responses adapter requires your own API key and explicit remote opt-in. Substitute supported model IDs available to your account:

```powershell
$env:OPENAI_API_KEY = "YOUR_KEY"
doctestkit compare demo-suite/suite.json --adapter openai:MODEL_A --adapter openai:MODEL_B --allow-remote
```

API costs and provider data handling apply. Only transmit authorized data. The published test suite uses mocked API responses, not a paid live request.

## Commands

| Command | Purpose |
|---|---|
| `init DIRECTORY --profile advanced` | Generate 15-case synthetic suite (classic is default) |
| `--include-scan` / `--include-broken` | Add a scanned or deliberately incomplete PDF |
| `serve [MANIFEST] --open` | Local interactive Workbench |
| `validate MANIFEST` | Validate schema, references and matcher settings |
| `schema manifest` / `schema result` | Export JSON schemas |
| `run MANIFEST` | Evaluate one adapter |
| `compare MANIFEST --adapter A --adapter B` | Same-fixture comparison |
| `mutate MANIFEST --limit 500` | Audit assertion detection on clean baseline results |
| `regress BASELINE_JSON CANDIDATE_JSON` | Detect new failures, recovered assertions and gate release |
| `--require-clean` / `--max-p95-ms NUMBER` | Optional strict candidate and latency gates |
| `--case CASE_ID` | Repeatable selection for run/compare/mutate |
| `--show-values` | Include expected/actual values and quotes (run/compare/serve only) |
| `--ocr` | Local OCR fallback |
| `--allow-remote` | Permit explicitly selected OpenAI adapters |

Exit codes: **0** pass, **1** assertion or gate failure, **2** configuration/I/O error. A regression gate can pass with existing failures unless `--require-clean` is set.

## Verification and development

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

With OCR installed, the advanced + scanned pack recorded **16/16 passing cases, 51/51 verified fields, 50/50 verified citations and 424/424 checks** with its fixture reference extractor. The deliberately faulty adapter failed all 16 cases. Mutation audit detected all **273 attempted** single-fault variants. These numbers describe synthetic regression fixtures only, not production accuracy. See [TEST_REPORT.md](TEST_REPORT.md).

Browser smoke and OCR checks are provided in CI. Run the browser script with Playwright and Chromium installed: `python tests/browser_smoke.py`.

## Documentation

- [Manifest and matcher reference](docs/manifest.md)
- [Adapters](docs/adapters.md)
- [Workbench and recorded preview](docs/workbench.md)
- [Regression and mutation testing](docs/analysis.md)
- [Architecture and limitations](docs/architecture.md)
- [Contributing](CONTRIBUTING.md) · [Security policy](SECURITY.md) · [Release checklist](docs/release.md)

## Privacy and limitations

No telemetry or paid API calls by default. Local source inspection exposes the PDFs to the local user. The default report excludes raw expected/actual values and quotes; case metadata and adapter names may still be sensitive. Use trusted fixture files and trusted plugins. The service binds only to IPv4 loopback with request-token and origin checks; it is not a multi-user or public upload server.

Literal evidence checks are not semantic entailment. OCR may misread documents; text-containing pages with faulty hidden OCR layers are not automatically re-OCRed. p95 is nearest-rank, measured on adapter execution time (not OCR or parser time), and small fixture suites are not statistically robust benchmarks. The remote adapter is mocked in local tests; live API use remains credential-dependent.

MIT licensed. All included source documents are synthetic.
