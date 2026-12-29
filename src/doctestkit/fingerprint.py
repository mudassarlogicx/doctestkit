"""Fingerprint selected suite declarations and source files for like-for-like comparisons."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
from .suite import resolve_document, MAX_PDF_BYTES

def suite_fingerprint(suite, root: Path, selected: set[str]) -> str:
    digest = hashlib.sha256()
    digest.update(b"doctestkit-input-v1\0")
    hashes = {}
    for case in suite.cases:
        if selected and case.id not in selected:
            continue
        digest.update(json.dumps(case.model_dump(mode="json"),ensure_ascii=False,sort_keys=True,separators=(",",":")).encode())
        for spec in case.documents:
            if spec.path not in hashes:
                try:
                    path = resolve_document(root, spec.path)
                    if path.stat().st_size > MAX_PDF_BYTES:
                        hashes[spec.path] = "oversized"
                    else:
                        h = hashlib.sha256()
                        with path.open("rb") as file:
                            for chunk in iter(lambda: file.read(1024*1024), b""):
                                h.update(chunk)
                        hashes[spec.path] = h.hexdigest()
                except (OSError, ValueError):
                    hashes[spec.path] = "unavailable"
            digest.update(hashes[spec.path].encode())
    return digest.hexdigest()
