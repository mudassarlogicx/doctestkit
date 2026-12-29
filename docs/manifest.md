# Suite manifest reference (schema v1)

A suite is a JSON file next to its source PDFs. Generate a starter with `doctestkit init my-suite`; edit its declarations to test your own documents. All paths are relative to the manifest directory, use forward slashes, and must resolve inside that directory. IDs are ASCII letters, digits, hyphens, or underscores (up to 80 characters, starting with a letter or digit).

```json
{
  "schema_version": 1,
  "name": "Sample extraction checks",
  "cases": [
    {
      "id": "invoice",
      "description": "Invoice field and evidence checks",
      "instruction": "Extract the requested fields. Return null for missing data.",
      "documents": [
        {
          "id": "invoice",
          "path": "pdfs/invoice.pdf",
          "expected_pages": 1,
          "page_markers": {"1": "SAMPLE INVOICE A"}
        }
      ],
      "fields": {
        "invoice_id": "Invoice ID",
        "invoice_date": "Invoice date",
        "contact": "Contact"
      },
      "expected": {
        "invoice_id": {
          "value": "DTK-INV-104",
          "matcher": "exact",
          "citation": {"document_id": "invoice", "page": 1}
        },
        "invoice_date": {
          "value": "2026-11-18",
          "matcher": "date",
          "citation": {"document_id": "invoice", "page": 1}
        },
        "contact": {"value": null}
      }
    }
  ]
}
```

## Contract

- `fields` maps lookup keys to hints shown to the adapter. Every key must appear in `expected`.
- `expected` is the test oracle and stays with the runner, not the adapter request.
- Non-null values require the expected document ID and page number (positive, 1-based). A null expected value must not have a citation.
- `literal_evidence` defaults to true. Set it to false only for a derived value not printed verbatim. The value, citation target and existence of the quote are still checked; semantic derivation is not independently proven.
- A result must include every expected field and no additional fields.
- `page_markers` is optional. Keys are canonical 1-based page numbers encoded as strings. Declare a distinctive marker per page to detect reordered or missing content.
- Duplicate case/document IDs and unknown keys are rejected.
- A page without extractable text fails the integrity check by default. Enable optional local OCR for image-only scans. Intentionally blank pages still fail in this release.

## Matchers

| Matcher | Behavior |
|---|---|
| exact (default) | Same JSON scalar type and value. String case is significant. |
| text | Casefolded text with Unicode NFKC and collapsed whitespace; no fuzzy matching. |
| date | ISO YYYY-MM-DD and unambiguous named-month dates such as 18 Nov 2026 or November 18, 2026. Numeric slash dates are deliberately rejected. |
| decimal | Numeric comparison using Python Decimal for finite, plain decimal strings and numbers. Standard comma thousands separators accepted. No currency symbols, percent signs, or scientific notation. |

For null, all matchers require null. A zero, false, or an empty string is not null. Empty expected strings are rejected to encourage explicit nulls.

Quotes must actually occur on the cited page after Unicode and whitespace normalization (case preserved), with boundary checks for partial words. Literal evidence checks are conservative and are not semantic entailment: a quote can contain a correct value in the wrong context. Use precise expected source locations and keyword-rich fixtures, and include humans in high-stakes review.

## Schema files

- [manifest.schema.json](manifest.schema.json)
- [result.schema.json](result.schema.json)

The runtime also enforces relationships (e.g., matching field keys and valid citation targets) that JSON Schema alone does not express.

```bash
doctestkit validate demo-suite/suite.json
doctestkit schema manifest
```

## Advanced assertions (0.2)

Existing schema-v1 manifests remain accepted. New fields are optional for backward-compatible loading in DocTestKit 0.2; the older 0.1 reader does not accept the new properties.

- A case can specify `tags: ["finance", "provenance"]`.
- A non-null expected field can specify additional accepted document/page targets:
  `"alternate_citations": [{"document_id":"copied_receipt","page":1}]`. The actual result still returns one citation, and its quote must occur on that source page.
- `"quote_contains": ["Refund"]` requires that literal context in the cited quote (not just the page). This catches two fields with the same amount on the same page. Matching uses whitespace/Unicode normalization but preserves case.
- `"tolerance": "0.01"` on a decimal expected field accepts values within that absolute amount. Citation value checks still require the returned value in its quote. No relative or fuzzy tolerance is implied.
- Document OCR mode is selected at run time with `--ocr`; no fixture is silently sent out.

A case may include cross-field constraints evaluated independently of individual field correctness:

```json
"constraints": [
  {"id":"balance_total","kind":"sum_equals","fields":["subtotal","tax","total"],"tolerance":"0.01"},
  {"id":"chronology","kind":"date_order","fields":["start_date","end_date"]},
  {"id":"same_account","kind":"equal","fields":["account_id","confirmed_id"]}
]
```

`sum_equals` compares the sum of all fields except the last to the last, optionally within an absolute decimal tolerance. `less_equal` compares two numeric fields, `date_order` checks two normalized dates, and `equal`/`different` use exact typed scalar equality. Missing/null input fails a rule. All constraints must reference existing, distinct fields; IDs are unique within each case.

Rules are not program code, arbitrary expressions, or semantic inference.
