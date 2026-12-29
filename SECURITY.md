# Security and privacy

This release is a developer test tool for trusted local environments. Do not deploy it as an unauthenticated network-facing upload service.

- Never commit environment files, API credentials, private PDFs, or reports containing real document values.
- Treat local plugins as arbitrary executable code. Review before loading.
- The PDF reader enforces file, page and extracted-text limits, but malformed PDFs may still require sandboxing, time limits or memory limits.
- OpenAI is opt-in. Only send authorized data; provider retention terms are separate.
- Default reports omit raw expected/actual values and quotes, but suite metadata may still be sensitive.
- If you find a security vulnerability, do not publish secrets or exploit details in an issue. After publishing the repository, use GitHub private vulnerability reporting if enabled, or contact the maintainer privately.

DocTestKit is not a certification of document accuracy, regulatory compliance, or fitness for safety-critical decisions.

- The Workbench binds only to 127.0.0.1 and checks the Host, Origin, and a random session token on state-changing requests. Do not tunnel or publish the local service.
- OCR is local and optional; bounded raster and subprocess timeout do not replace process sandboxing for unknown files.
- Workbench history persists on disk, including values if enabled during a previous run. Archive or remove local history intentionally.
