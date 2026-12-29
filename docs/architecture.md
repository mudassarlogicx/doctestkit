# Architecture

```mermaid
flowchart LR
    M[Suite manifest] --> R[Runner]
    P[PDF fixtures] --> I[Text reader or local OCR]
    I --> R
    R -->|case instructions, field hints, pages| A[Extraction adapter]
    A -->|values and citations| R
    M --> C[Deterministic assertions]
    R --> C
    C --> H[HTML / JSON / JUnit / CSV]
    C --> U[Mutation auditor]
    H --> G[Regression gate]
    H --> W[Local Workbench and history]
```

| Module | Responsibility |
|---|---|
| models | Pydantic contracts, case declarations, constraints and citation targets |
| fixtures | Classic and advanced synthetic PDF packs plus optional raster-only scan |
| suite / ocr | Relocatable PDF reader, bounded optional local OCR |
| fingerprint | Selected case declarations and exact document-byte fingerprint |
| adapters / openai_adapter | Baseline, JSON, custom Python and explicit remote extraction adapter |
| matching / constraints | Deterministic normalization, literal provenance and cross-field rules |
| runner | Separate document, value, citation, rule and timing outcomes |
| analysis_tools | Baseline regression gates and single-fault mutation coverage |
| reporting | Redacted-by-default HTML, JSON, JUnit and CSV |
| workbench / web | Loopback server, persistent report history and responsive local interface |

## Evaluation semantics

Every requested field is counted, even when an adapter fails. Citation coverage counts only required non-null source citations; value accuracy and complete field verification are reported separately. Document integrity and cross-field checks can fail the case even when all extracted fields pass. Check totals vary because missing results prevent downstream assertions. Compare case and field rates rather than using a check count as an aggregate accuracy score.

## Non-goals and threat model

- The runner is not a sandbox or hostile-file upload service. PDF/OCR size and page limits and OCR subprocess timeout reduce accidental resource consumption, not all denial-of-service threats.
- Local plugins execute arbitrary Python. The adapter interface withholds the oracle, but a trusted process can read its local files.
- Literal quote existence, alternative targets and required context are not semantic entailment. High-stakes workflows still require qualified review.
- OCR falls back on empty-text pages; mixed/incorrect embedded text is not automatically rerendered. OCR performs local recognition and may make mistakes; installation of Tesseract and language files is external.
- Report metadata remains visible when values are redacted. Workbench history is local, persistent and not encrypted by the application.
- No claim of broad production reliability from a synthetic suite, no automatic cost estimate, and no live model test without credentials.
- The Workbench is single-user and loopback-only; no public upload, hosting, arbitrary server paths or credential entry.
