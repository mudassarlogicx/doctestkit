# Verification report — DocTestKit 0.2.0

Environment: Linux, Python 3.12.16, local Tesseract 5.5.0. Synthetic fixture data only. No paid model calls or client data.

| Test | Observed result |
|---|---|
| Automated unit/integration tests | **66/66 passed**, including all 39 original tests |
| Advanced + scan reference extractor | **16/16 cases**, **51/51 fields**, **50/50 required citations**, **424/424 checks** |
| Deliberately faulty extractor | **16/16 cases flagged**; expected exit 1 |
| Local scanned PDF | Real OCR passed for image-only invoice; no-OCR run failed as expected |
| Mutation audit | **273/273 attempted faults detected**; 0 survived, 0 skipped, no truncation |
| Release regression gate | 67 case/field/check changes flagged; expected exit 1 |
| Custom Python adapter | 16/16 advanced/scanned cases passed |
| Workbench local HTTP | Run, compare, mutate, regression, source PDF, report export, persisted history, lock and invalid-request security tested |
| Optional OpenAI | Request/response behavior tested with mocks; live API not called |
| Frontend | JS syntax and Node DOM-stub smoke passed (recorded preview, case search, embedded PDF links, history and all result views); HTML structure checked |
| Package | Wheel and source package built; installed wheel and bundled Workbench resource smoke tested |

The results describe the included synthetic fixtures, not production extraction accuracy. The mutation auditor measures detection of the attempted single-fault variants, not every possible failure. Regression changes can share a root cause.

**Remaining verification:** graphical browser rendering was not run locally because a Chromium executable was unavailable. A reproducible Playwright browser smoke test and GitHub Actions OCR/browser job are included. Remote CI matrix, live OpenAI model calls, PyPI publishing and external adoption are not yet verified.

Raw unit-test output is in docs/verification.log. The examples/advanced-report directory contains actual recorded run/mutation/regression artifacts. Reproduce with:

```bash
python -m pip install ".[ocr]"
python -m unittest discover -s tests -v
doctestkit run examples/advanced-suite/suite.json --ocr
doctestkit mutate examples/advanced-suite/suite.json --ocr
```
