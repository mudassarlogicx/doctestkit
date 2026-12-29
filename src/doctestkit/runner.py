"""Run deterministic checks over document extraction results."""
from __future__ import annotations

import math
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any, Mapping

from .adapters import Adapter
from .constraints import evaluate_constraint, field_matches, tolerance_value
from .fingerprint import suite_fingerprint
from .matching import evidence_contains, quote_exists, date_value, decimal_value
from .models import CaseInput, ExtractionResult
from .suite import load_suite, read_document


def _check(code, passed, message, *, field=None, document=None, values=None, constraint=None):
    result = {"code": code, "passed": bool(passed), "message": message}
    for key, value in (("field",field),("document",document),("values",values),("constraint",constraint)):
        if value is not None:
            result[key] = value
    return result


def validate_matchers(suite):
    for case in suite.cases:
        for name, field in case.expected.items():
            if field.value is None:
                continue
            if field.matcher == "date" and date_value(field.value) is None:
                raise ValueError(f"invalid expected date in {case.id}/{name}")
            if field.matcher == "decimal" and decimal_value(field.value) is None:
                raise ValueError(f"invalid expected decimal in {case.id}/{name}")
            tolerance_value(field.tolerance)
        for rule in case.constraints:
            tolerance_value(rule.tolerance)


def evaluate_result(case, inputs, result: ExtractionResult, *, show_values: bool = False):
    """Pure assertion engine, reused by the runner and mutation auditor."""
    checks = []
    extra = set(result.fields) - set(case.expected)
    checks.append(_check("fields.unexpected", not extra,
                         f"{len(extra)} unexpected field(s)." if extra else "No unexpected fields."))
    by_id = {d.id: d for d in inputs}
    outcomes = {}
    for name, exp in case.expected.items():
        field_checks = []
        if name not in result.fields:
            field_checks.append(_check("field.present", False, "Required result field is absent.", field=name))
        else:
            actual = result.fields[name]
            field_checks.append(_check("field.present", True, "Result field is present.", field=name))
            ok = field_matches(exp.value, actual.value, exp.matcher, exp.tolerance)
            values = {"expected": exp.value, "actual": actual.value} if show_values else None
            field_checks.append(_check("field.value", ok,
                f"Value matches ({exp.matcher})." if ok else f"Value mismatch ({exp.matcher}).",
                field=name, values=values))
            cite = actual.citation
            target = exp.citation
            if target is None:
                field_checks.append(_check("citation.absent", cite is None,
                    "Missing value has no citation." if cite is None else "Missing expected value should not have a citation.", field=name))
            else:
                field_checks.append(_check("citation.present", cite is not None,
                    "Citation provided." if cite else "Required citation missing.", field=name))
                if cite:
                    targets = [target, *exp.alternate_citations]
                    correct = any(cite.document_id == t.document_id and cite.page == t.page for t in targets)
                    field_checks.append(_check("citation.target", correct,
                        "Correct document and page." if correct else "Wrong document or page.", field=name,
                        values={"expected":target.model_dump(),
                                **({"alternatives":[t.model_dump() for t in exp.alternate_citations]} if exp.alternate_citations else {}),
                                "actual":{"document_id":cite.document_id,"page":cite.page}} if show_values else None))
                    doc = by_id.get(cite.document_id)
                    exists = doc is not None and 1 <= cite.page <= len(doc.pages) and quote_exists(cite.quote, doc.pages[cite.page-1])
                    field_checks.append(_check("citation.quote", exists,
                        "Quote found in cited page." if exists else "Quote not found in cited page.", field=name,
                        values={"quote":cite.quote} if show_values else None))
                    if exp.literal_evidence:
                        supported = evidence_contains(actual.value, cite.quote, exp.matcher)
                        field_checks.append(_check("citation.value", supported,
                            "Quote contains extracted value." if supported else "Quote does not contain extracted value.", field=name))
                    if exp.quote_contains:
                        context = all(quote_exists(phrase, cite.quote) for phrase in exp.quote_contains)
                        field_checks.append(_check("citation.context", context,
                            "Required context found in quote." if context else "Required context missing from quote.",
                            field=name))
        outcome = {
            "passed": all(c["passed"] for c in field_checks),
            "value_passed": any(c["code"] == "field.value" and c["passed"] for c in field_checks),
            "citation_required": exp.citation is not None,
            "citation_passed": name in result.fields and all(c["passed"] for c in field_checks if c["code"].startswith("citation.")),
        }
        outcomes[name] = outcome
        checks.extend(field_checks)
    for rule in case.constraints:
        ok = evaluate_constraint(rule, result)
        checks.append(_check("constraint."+rule.kind, ok,
                             "Cross-field rule satisfied." if ok else "Cross-field rule failed.",
                             constraint=rule.id))
    return checks, outcomes


def _unavailable_outcomes(case):
    return {name: {"passed":False,"value_passed":False,
                   "citation_required":exp.citation is not None,"citation_passed":False}
            for name, exp in case.expected.items()}


def _p95(values):
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered)*.95)-1)] if ordered else 0.0


def run_suite(manifest: str | Path, adapter: Adapter, *, adapter_name: str = "custom",
              show_values: bool = False, select_cases: list[str] | None = None,
              ocr: bool = False, ocr_language: str = "eng") -> dict[str, Any]:
    """Evaluate an adapter. Reports hide document values/quotes by default."""
    path = Path(manifest).resolve()
    suite = load_suite(path)
    validate_matchers(suite)
    selected = set(select_cases or [])
    if selected - {case.id for case in suite.cases}:
        raise ValueError("unknown case selection")
    if ocr:
        from .ocr import check_ocr_available
        check_ocr_available(ocr_language)
    start = perf_counter()
    fingerprint = suite_fingerprint(suite, path.parent, selected)
    case_reports = []
    for case in suite.cases:
        if selected and case.id not in selected:
            continue
        case_start = perf_counter()
        checks = []
        inputs = []
        adapter_ms = 0.0
        outcomes = _unavailable_outcomes(case)
        field_total = len(case.expected)
        ocr_pages = 0
        adapter_executed = False
        for spec in case.documents:
            try:
                doc = read_document(path.parent, spec, ocr=ocr, ocr_language=ocr_language)
            except Exception as exc:
                checks.append(_check("document.read", False, f"Document could not be read ({type(exc).__name__}).", document=spec.id))
                continue
            inputs.append(doc)
            checks.append(_check("document.read", True, "PDF read successfully.", document=spec.id))
            num_pages = len(doc.pages)
            checks.append(_check("document.page_count", num_pages == spec.expected_pages,
                f"Expected {spec.expected_pages} pages; found {num_pages}.", document=spec.id))
            for number, page in enumerate(doc.pages, 1):
                method = doc.methods[number-1] if doc.methods else "text"
                ocr_pages += int(method == "ocr")
                checks.append(_check("document.text", bool(page.strip()),
                    f"Page {number} contains extractable text ({method})." if page.strip() else f"Page {number} has no extractable text; try --ocr for scans.",
                    document=spec.id))
            for number, marker in spec.page_markers.items():
                i = int(number)
                found = i <= num_pages and quote_exists(marker, doc.pages[i-1])
                checks.append(_check("document.page_marker", found,
                    f"Page {i} marker verified." if found else f"Page {i} expected marker missing.", document=spec.id))

        if len(inputs) != len(case.documents):
            checks.append(_check("adapter.skipped", False, "Extraction skipped because a document could not be read."))
        else:
            request = CaseInput(case.id, case.instruction, tuple(inputs), dict(case.fields))
            started = perf_counter()
            adapter_executed = True
            try:
                value = adapter(request)
                if isinstance(value, ExtractionResult):
                    value = value.model_dump()
                result = ExtractionResult.model_validate(value)
            except Exception as exc:
                adapter_ms = (perf_counter() - started) * 1000
                checks.append(_check("adapter.result", False, f"Adapter failed or returned invalid data ({type(exc).__name__})."))
            else:
                adapter_ms = (perf_counter() - started) * 1000
                checks.append(_check("adapter.result", True, "Adapter returned a valid result."))
                result_checks, outcomes = evaluate_result(case, inputs, result, show_values=show_values)
                checks.extend(result_checks)
        passed = all(c["passed"] for c in checks)
        case_reports.append({"id":case.id,"description":case.description,"tags":case.tags,"passed":passed,
            "fields_total":field_total,"fields_passed":sum(v["passed"] for v in outcomes.values()),
            "values_passed":sum(v["value_passed"] for v in outcomes.values()),
            "citations_total":sum(v["citation_required"] for v in outcomes.values()),
            "citations_passed":sum(v["citation_required"] and v["citation_passed"] for v in outcomes.values()),
            "field_results":outcomes,"checks_total":len(checks),"checks_passed":sum(c["passed"] for c in checks),
            "ocr_pages":ocr_pages,"adapter_executed":adapter_executed,
            "adapter_ms":round(adapter_ms,2),"duration_ms":round((perf_counter()-case_start)*1000,2),
            "checks":checks})
    summary = {
        "cases_total":len(case_reports),"cases_passed":sum(c["passed"] for c in case_reports),
        **{key:sum(c[key] for c in case_reports) for key in
           ("fields_total","fields_passed","values_passed","citations_total","citations_passed","checks_total","checks_passed","ocr_pages")},
        "adapter_ms":round(sum(c["adapter_ms"] for c in case_reports),2),
        "p95_adapter_ms":_p95([c["adapter_ms"] for c in case_reports if c["adapter_executed"]]),
        "duration_ms":round((perf_counter()-start)*1000,2)}
    summary["cases_failed"] = summary["cases_total"] - summary["cases_passed"]
    summary["fields_failed"] = summary["fields_total"] - summary["fields_passed"]
    return {"schema_version":1,"kind":"run","suite":suite.name,"suite_fingerprint":fingerprint,"adapter":adapter_name,
            "settings":{"ocr":ocr,"ocr_language":ocr_language if ocr else None},
            "created_at":datetime.now(timezone.utc).isoformat(),"values_included":show_values,
            "passed":summary["cases_failed"] == 0,"summary":summary,"cases":case_reports}


def compare_runs(manifest: str | Path, adapters: Mapping[str, Adapter], *,
                 show_values: bool = False, select_cases: list[str] | None = None,
                 ocr: bool = False, ocr_language: str = "eng") -> dict[str, Any]:
    """Run the same suite against at least two named adapters."""
    if len(adapters) < 2:
        raise ValueError("comparison requires at least two distinct adapters")
    reports = [run_suite(manifest, adapter, adapter_name=name,
                         show_values=show_values, select_cases=select_cases, ocr=ocr, ocr_language=ocr_language)
               for name, adapter in adapters.items()]
    fingerprints = {r["suite_fingerprint"] for r in reports}
    if len(fingerprints) != 1:
        raise ValueError("suite changed during comparison; regenerate reports")
    return {"schema_version":1,"kind":"comparison","suite":reports[0]["suite"],
            "suite_fingerprint":reports[0]["suite_fingerprint"],
            "created_at":datetime.now(timezone.utc).isoformat(),
            "passed":all(r["passed"] for r in reports),"runs":reports}
