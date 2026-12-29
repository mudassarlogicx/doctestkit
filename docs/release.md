# First public release checklist

This checkout is ready to review, build and publish. It has not been pushed or published on your behalf.

1. Create a **new** GitHub repository using your own account. Do not publish any existing client repository.
2. Check that the project name is available on GitHub/PyPI. The local distribution is named `doctestkit`; if PyPI has taken it, choose a distinctive distribution name and update `pyproject.toml`/docs.
3. Verify your preferred maintainer identity for the MIT copyright and package authors. The initial files use "DocTestKit contributors."
4. Review the source, especially the privacy/security documentation. Ensure no real confidential data is present.
5. Initialize Git and push:

```bash
git init -b main
git add .
git commit -m "Release DocTestKit 0.2.0"
git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPOSITORY.git
git push -u origin main
```

6. Review GitHub Actions results. Enable private vulnerability reporting and set repository description, license, and topics (python, rag, pdf, testing, extraction).
7. Build wheel and source distribution, then check package metadata:

```bash
python -m pip install build twine
python -m build
python -m twine check dist/*
```

8. After checking availability and ownership, publish using PyPI Trusted Publishing or your own authenticated release workflow. Do not share publishing credentials. Make a GitHub release tagged `v0.2.0`. Confirm install from the public index before advertising `pip install doctestkit`.
9. Post a short real demo and invite feedback, implement user-reported issues, maintain versions and accept contributions.
10. If and when the project demonstrates genuine usefulness and active maintenance, consider applying to [Codex for Open Source](https://openai.com/form/codex-for-oss/). The program evaluates meaningful usage, ecosystem importance and ongoing maintenance. Publishing a repository alone does not guarantee approval. Do not fabricate usage, stars or contributions.
