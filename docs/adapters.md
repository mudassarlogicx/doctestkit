# Adapter integration guide

Any callable that accepts a `doctestkit.CaseInput` and returns a dict or `ExtractionResult` can be evaluated.

## Input

`CaseInput` exposes:
- `id`: case identifier.
- `instruction`: extraction instruction (e.g. choose latest revision).
- `fields`: key-to-label/instruction mapping.
- `documents`: tuple of DocumentInput objects, each with a stable ID, local Path, and tuple of extracted page text.

The adapter may use the PDF path to invoke your own OCR service, document parser, FastAPI endpoint, or RAG pipeline. For image-only pages, enable the optional local OCR fallback. Without OCR, image-only citations cannot pass built-in checks. Expected answers are not passed through the API, but trusted local Python plugins can access the filesystem; run only code you trust.

## Output

```python
def extract(case):
    # Call your existing extraction pipeline here.
    # Then map its output to the following schema:
    return {
        "fields": {
            "order_id": {
                "value": "DTK-ORDER-44",
                "citation": {
                    "document_id": "delivery",
                    "page": 1,
                    "quote": "Order ID: DTK-ORDER-44",
                },
            },
        }
    }
```

This illustrative result is valid only for a manifest requesting that one field. Return all requested keys and explicit null for absent values. See the runnable [custom adapter](../examples/custom_adapter.py) for an implementation without a paid API.

### Python command

From the project root, after installing:
```bash
python -m doctestkit run examples/demo-suite/suite.json --adapter python:examples.custom_adapter:extract --out reports/custom
```

### Exported result files

Export `<case-id>.json` for each requested test from your own system. Then run `doctestkit run MANIFEST --adapter json:OUTPUT_DIRECTORY`. The runner reads and validates each result separately. A missing or malformed JSON file fails its case rather than crashing the entire suite.

### OpenAI adapter

`openai:MODEL_ID` uses `POST https://api.openai.com/v1/responses` with a structured output schema, requests `store:false`, and transmits extracted text, field hints and extraction instruction. It does not transmit the expected values, local file paths or the PDF bytes. It requires `OPENAI_API_KEY` and `--allow-remote` on the CLI. No model is hardcoded. Choose a model supporting structured outputs and available to the API account. Pricing, provider data handling and access vary.

The adapter does not retry: timeouts, HTTP errors, malformed outputs, refusals and incomplete responses fail explicitly. Reports do not include provider response bodies or exception messages by default. API integration is covered by mocked tests; live credentials must be supplied to run a real-model comparison. See [OpenAI structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs).

## Reports and CI

The built-in report writers produce JSON, HTML, JUnit XML, and CSV failure summaries. Values and quotes are redacted by default, but identifiers, field names, descriptions, filenames in adapter arguments and timing are visible. Avoid sensitive test metadata and never commit reports with `--show-values` unless authorized. The runner measures adapter wall-clock time and nearest-rank p95 separately from whole-case time, but does not calculate model token consumption or price.

```yaml
- name: Install testing library
  run: python -m pip install .
- name: Verify extraction
  run: doctestkit run examples/demo-suite/suite.json --adapter baseline --out reports/run
```
