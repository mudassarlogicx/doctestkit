# Local Workbench

Run `doctestkit serve --open`. The CLI prints a URL such as http://127.0.0.1:8765. Use `--port 0` to request a free port; Ctrl+C stops the server.

## Views

- **Run suite:** select a registered extractor, one or more fixtures and mode (evaluation, comparison, mutation). Add a run label for your history.
- **Cases & sources:** search by ID, description, field or tag; inspect the source PDFs.
- **Run history:** reopen saved runs and export HTML, JSON, CSV and (for evaluations) JUnit XML. The most recent 100 completed entries are listed; older run directories remain on disk.
- **Regression:** choose two individual saved runs with the same fixture fingerprint. Require a fully passing candidate or set an absolute adapter p95 latency gate. A comparison report is not an individual run.
- **Last result:** inspect separate case, field, citation, constraint and timing findings. Toggle failed-only view.

The service creates an advanced demo pack the first time you start it without a manifest. To generate a demo with a scanned fixture, use a separate empty workspace and `--ocr`, after installing the OCR dependencies. Existing fixture folders are not overwritten. To edit fixture declarations, stop the Workbench, edit the suite JSON, and start again.

```bash
doctestkit serve --workspace .dtk-ocr --ocr --open
python -m doctestkit serve my-suite/suite.json --workspace my-runs --adapter python:examples.custom_adapter:extract --open
```

The only default adapters are baseline and demo-bad. Additional adapters are explicitly registered by the command. Trusted Python plugins execute local code; choose them carefully. Selecting a registered remote adapter may transmit page text; it must have been allowed at startup.

## Privacy

The Workbench is loopback-only with a random request token, origin/Host validation, read-only PDF access within the fixture root, and no upload or shell command endpoints. It is deliberately not a hosted SaaS. Do not expose it to other devices or browsers through a tunnel/reverse proxy. Anyone using the same local account/browser may see the local data. Historical `--show-values` reports remain readable in their history directory; disabling the flag only affects future runs. Delete or move the workspace directory to remove/archive its stored history.

## Portable preview

Generate a read-only standalone HTML preview from actual reference, faulty, comparison, mutation and regression runs:

```bash
python -m examples.generate_preview workbench-preview.html --include-scan
```

Omit `--include-scan` if optional OCR is unavailable. The preview embeds synthetic source PDFs and generated reports. It works offline, allows interactive case search, recorded history, report inspection and downloads; it does not execute new runs or make network requests. The source-checkout example deliberately marks failing runs as failed.

## Browser smoke

Install Playwright and Chromium, then run `python tests/browser_smoke.py` from the checkout. The test exercises run/comparison/mutation, case search, saved regression and mobile viewport overflow. The GitHub workflow includes this test. The separate Node DOM-stub script can exercise the recorded preview without a browser: `node tests/preview_smoke.cjs workbench-preview.html` (generate with --include-scan for this fixture-specific smoke test).
