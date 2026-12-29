# Contributing

Thanks for helping improve DocTestKit. We welcome bug reports, new synthetic fixtures, integrations and documentation improvements.

1. Fork the repository and create a focused branch.
2. Use Python 3.10 or newer.
3. Install the package with `python -m pip install -e .`.
4. Add a test for your change and run `python -m unittest discover -s tests -v`.
5. Test the CLI with a synthetic suite before opening a pull request.

Please include a reproducible example, expected behavior, actual behavior, and relevant version information. Use fictional/minimized fixtures; do not upload customer PDFs, transcripts, secrets or personally identifying information. Prefer deterministic, offline tests. If an optional integration needs credentials, mock its network boundary in CI.

Contributions are licensed under the project's MIT license. Be respectful, constructive and welcoming.
