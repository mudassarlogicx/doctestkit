"""Regression analysis, quality gates and mutation audits without model judging."""
from __future__ import annotations
import copy
import json
import math
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .models import ExtractionResult
from .matching import quote_exists
from .runner import evaluate_result, run_suite
from .suite import load_suite

MAX_REPORT_BYTES = 25 * 1024 * 1024

def read_run_report(path):
    p = Path(path)
    if p.stat().st_size > MAX_REPORT_BYTES:
        raise ValueError("report exceeds 25 MiB")
    report = json.loads(p.read_text(encoding="utf-8"))
    _validate_run(report)
    return report

def _validate_run(report):
    if not isinstance(report,dict) or report.get("kind") != "run":
        raise ValueError("a single run report is required")
    if not re.fullmatch("[a-f0-9]{64}",str(report.get("suite_fingerprint",""))):
        raise ValueError("report has no input fingerprint; recreate it using DocTestKit 0.2+")
    cases = report.get("cases")
    if not isinstance(cases,list) or not cases:
        raise ValueError("run has no cases")
    ids = []
    for case in cases:
        if not isinstance(case,dict) or not isinstance(case.get("id"),str) or type(case.get("passed")) is not bool:
            raise ValueError("invalid case data")
        ids.append(case["id"])
        outcomes = case.get("field_results")
        if not isinstance(outcomes,dict) or not outcomes or any(not isinstance(v,dict) or type(v.get("passed")) is not bool for v in outcomes.values()):
            raise ValueError("invalid field results")
        if not isinstance(case.get("checks"),list) or any(not isinstance(v,dict) or type(v.get("passed")) is not bool or not isinstance(v.get("code"),str) for v in case["checks"]):
            raise ValueError("invalid checks")
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate report cases")
    summary=report.get("summary")
    if not isinstance(summary,dict) or type(report.get("passed")) is not bool:
        raise ValueError("invalid run summary")
    latency=summary.get("p95_adapter_ms")
    if not isinstance(latency,(int,float)) or isinstance(latency,bool) or not math.isfinite(latency) or latency < 0:
        raise ValueError("invalid adapter latency")

def _check_map(case):
    counts = Counter()
    result = {}
    for check in case["checks"]:
        category=(check["code"],check.get("field",""),check.get("document",""),check.get("constraint",""))
        counts[category] += 1
        result[(*category,counts[category])] = check["passed"]
    return result

def regress(baseline, candidate, *, require_clean=False, max_p95_ms=None):
    """Compare checks/fields and optional absolute latency budget on identical input fixtures."""
    _validate_run(baseline); _validate_run(candidate)
    if baseline["suite_fingerprint"] != candidate["suite_fingerprint"]:
        raise ValueError("suite fingerprints differ; use identical fixtures and selected cases")
    if max_p95_ms is not None and (not math.isfinite(max_p95_ms) or max_p95_ms < 0):
        raise ValueError("max p95 must be finite and non-negative")
    before = {c["id"]:c for c in baseline["cases"]}
    after = {c["id"]:c for c in candidate["cases"]}
    if before.keys() != after.keys():
        raise ValueError("case selections differ")
    changes = []
    for id, old in before.items():
        new = after[id]
        if old["field_results"].keys() != new["field_results"].keys():
            raise ValueError("field selections differ")
        if old["passed"] != new["passed"]:
            changes.append({"case":id,"scope":"case","name":id,"status":"regressed" if old["passed"] else "fixed"})
        for name in old["field_results"]:
            a=old["field_results"][name]["passed"]; b=new["field_results"][name]["passed"]
            if a != b:
                changes.append({"case":id,"scope":"field","name":name,"status":"regressed" if a else "fixed"})
        check_before,check_after=_check_map(old),_check_map(new)
        for key, val in check_after.items():
            if not val and check_before.get(key,True):
                changes.append({"case":id,"scope":"check","name":key[0],"subject":next((x for x in key[1:4] if x),""),"status":"regressed"})
        for key,val in check_before.items():
            if not val and check_after.get(key) is True:
                changes.append({"case":id,"scope":"check","name":key[0],"subject":next((x for x in key[1:4] if x),""),"status":"fixed"})
    regression_count=sum(c["status"]=="regressed" for c in changes)
    fixes=sum(c["status"]=="fixed" for c in changes)
    p95=candidate["summary"]["p95_adapter_ms"]
    gates=[
        {"name":"No new failures","passed":regression_count==0},
        *([{"name":"Candidate has no failures","passed":candidate["passed"]}] if require_clean else []),
        *([{"name":f"p95 adapter latency <= {max_p95_ms:g} ms","passed":p95<=max_p95_ms}] if max_p95_ms is not None else []),
    ]
    return {"schema_version":1,"kind":"regression","suite":candidate.get("suite",""),
            "suite_fingerprint":candidate["suite_fingerprint"],"created_at":datetime.now(timezone.utc).isoformat(),
            "baseline":str(baseline.get("adapter","baseline")),"candidate":str(candidate.get("adapter","candidate")),
            "candidate_passed":candidate["passed"],"passed":all(g["passed"] for g in gates),
            "summary":{"regressions":regression_count,"fixes":fixes,
                       "baseline_p95_ms":baseline["summary"]["p95_adapter_ms"],"candidate_p95_ms":p95},
            "gates":gates,"changes":changes}

def _mutants(case, result):
    """Yield single-fault variants; no document text or values are reported."""
    original = result.model_dump()
    for name, spec in case.expected.items():
        def changed():
            return copy.deepcopy(original)
        mutant=changed(); mutant["fields"].pop(name)
        yield "drop-field",name,mutant
        mutant=changed()
        mutant["fields"][name]["value"]="DTK-MUTATION-INVALID" if spec.value is None else None
        yield "corrupt-value",name,mutant
        if spec.citation:
            mutant=changed(); mutant["fields"][name]["citation"]=None
            yield "missing-citation",name,mutant
            mutant=changed()
            mutant["fields"][name]["citation"]["page"]+=10000
            yield "wrong-page",name,mutant
            mutant=changed()
            mutant["fields"][name]["citation"]["quote"]="DTK-FABRICATED-EVIDENCE-7A6F"
            yield "fabricated-quote",name,mutant
            if spec.quote_contains:
                for other, field in result.fields.items():
                    if other != name and field.citation and field.value == result.fields[name].value and not all(quote_exists(phrase,field.citation.quote) for phrase in spec.quote_contains):
                        mutant=changed()
                        mutant["fields"][name]["citation"]=field.citation.model_dump()
                        if mutant != original:
                            yield "swap-context",name,mutant
                        break
        else:
            # A citation on an intentionally absent value must be rejected.
            for other in result.fields.values():
                if other.citation:
                    mutant=changed(); mutant["fields"][name]["citation"]=other.citation.model_dump()
                    yield "cite-missing-value",name,mutant
                    break
    mutant=copy.deepcopy(original)
    extra="dtk_mutant_extra"
    i=1
    while extra in mutant["fields"]:
        extra=f"dtk_mutant_extra_{i}";i+=1
    mutant["fields"][extra]={"value":None,"citation":None}
    yield "unexpected-field","",mutant

def mutation_audit(manifest, adapter, *, adapter_name="custom", select_cases=None, ocr=False,
                   ocr_language="eng", limit=500):
    """Extract once per case, then inject faults in memory against the same oracle."""
    if type(limit) is not int or not 1 <= limit <= 10000:
        raise ValueError("mutation limit must be between 1 and 10000")
    captured={}
    def capture(request):
        val=adapter(request)
        result=ExtractionResult.model_validate(val.model_dump() if isinstance(val,ExtractionResult) else val)
        captured[request.id]=(request.documents,result.model_copy(deep=True))
        return result
    base=run_suite(manifest,capture,adapter_name=adapter_name,select_cases=select_cases,
                   ocr=ocr,ocr_language=ocr_language)
    passed={c["id"] for c in base["cases"] if c["passed"]}
    suite=load_suite(manifest)
    records=[]
    skipped=[c["id"] for c in base["cases"] if not c["passed"]]
    truncated=False
    for case in suite.cases:
        if case.id not in passed:
            continue
        documents,original=captured[case.id]
        for kind,field,mutated in _mutants(case,original):
            if len(records)>=limit:
                truncated=True
                break
            checks,_=evaluate_result(case,documents,ExtractionResult.model_validate(mutated))
            failed=[c["code"] for c in checks if not c["passed"]]
            records.append({"case":case.id,"field":field,"mutation":kind,"detected":bool(failed),"failed_checks":failed})
        if truncated: break
    detected=sum(r["detected"] for r in records)
    by_type={}
    for record in records:
        group=by_type.setdefault(record["mutation"],{"total":0,"detected":0})
        group["total"]+=1; group["detected"]+=int(record["detected"])
    return {"schema_version":1,"kind":"mutation","suite":suite.name,
            "suite_fingerprint":base["suite_fingerprint"],"adapter":adapter_name,"created_at":datetime.now(timezone.utc).isoformat(),
            "passed":bool(records) and not skipped and detected==len(records),
            "summary":{"mutations_total":len(records),"mutations_detected":detected,
                       "mutations_survived":len(records)-detected,"detection_percent":round(100*detected/max(1,len(records)),2),
                       "baseline_cases_passed":base["summary"]["cases_passed"],"baseline_cases_total":base["summary"]["cases_total"],
                       "truncated":truncated},
            "by_type":by_type,"skipped_cases":skipped,"mutations":records}
