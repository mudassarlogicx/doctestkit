import json
import tempfile
import unittest
from pathlib import Path

from doctestkit import generate_suite, run_suite, compare_runs
from doctestkit.adapters import baseline, demo_bad
from doctestkit.analysis_tools import mutation_audit, regress, read_run_report
from doctestkit.constraints import field_matches, tolerance_value
from doctestkit.reporting import write_reports, write_analysis, csv_safe
from doctestkit.suite import load_suite
from doctestkit.models import Suite
from doctestkit.ocr import check_ocr_available

class AdvancedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.tmp.name)
        cls.manifest=generate_suite(cls.root/"advanced",profile="advanced")
        cls.good=run_suite(cls.manifest,baseline,adapter_name="baseline")
        cls.bad=run_suite(cls.manifest,demo_bad,adapter_name="demo-bad")
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()

    def test_advanced_pass(self):
        self.assertEqual(self.good["summary"]["cases_passed"],15)
        self.assertEqual(self.good["summary"]["fields_passed"],48)
        self.assertTrue(self.good["passed"])
        self.assertEqual(self.good["summary"]["citations_total"],47)
        self.assertEqual(self.good["summary"]["citations_passed"],47)

    def test_advanced_bad_cases_all_detected(self):
        self.assertFalse(self.bad["passed"])
        self.assertEqual(self.bad["summary"]["cases_failed"],15)
        self.assertLess(self.bad["summary"]["values_passed"],48)

    def test_required_context_catches_same_value(self):
        c=next(c for c in self.bad["cases"] if c["id"]=="same_value_context")
        failed=[v["code"] for v in c["checks"] if not v["passed"]]
        self.assertEqual(failed,["citation.context"])

    def test_reverse_revision(self):
        c=next(c for c in self.good["cases"] if c["id"]=="reverse_revision")
        self.assertTrue(c["passed"])

    def test_alternate_citation(self):
        c=next(c for c in self.good["cases"] if c["id"]=="alternate_sources")
        self.assertTrue(c["passed"])
        self.assertTrue(c["field_results"]["order_reference"]["citation_passed"])

    def test_cross_field_constraints(self):
        codes={v["code"] for c in self.bad["cases"] for v in c["checks"] if not v["passed"]}
        self.assertTrue({"constraint.sum_equals","constraint.date_order","constraint.less_equal","constraint.equal"}<=codes)

    def test_tolerance(self):
        self.assertTrue(field_matches("100.00","100.01","decimal","0.01"))
        self.assertFalse(field_matches("100.00","100.011","decimal","0.01"))
        self.assertFalse(field_matches("0",None,"decimal","0.01"))
        for invalid in ("-0.01","nan","abc"):
            with self.assertRaises(ValueError):tolerance_value(invalid)

    def test_constraint_unknown_field_rejected(self):
        raw=json.loads(self.manifest.read_text())
        raw["cases"][0]["constraints"]=[{"id":"bad","kind":"equal","fields":["invoice_id","unknown"]}]
        with self.assertRaises(ValueError):Suite.model_validate(raw)

    def test_null_context_rejected(self):
        raw=json.loads(self.manifest.read_text())
        raw["cases"][2]["expected"]["phone"]["quote_contains"]=["Phone"]
        with self.assertRaises(ValueError):Suite.model_validate(raw)

    def test_regression_detected(self):
        r=regress(self.good,self.bad,require_clean=True)
        self.assertFalse(r["passed"]);self.assertGreater(r["summary"]["regressions"],0)
        self.assertTrue(any(c["scope"]=="field" for c in r["changes"]))

    def test_regression_fixes(self):
        r=regress(self.bad,self.good)
        self.assertTrue(r["passed"]);self.assertGreater(r["summary"]["fixes"],0)
        self.assertEqual(r["summary"]["regressions"],0)

    def test_regression_same_run_and_latency_gate(self):
        self.assertTrue(regress(self.good,self.good)["passed"])
        clone=json.loads(json.dumps(self.good))
        clone["summary"]["p95_adapter_ms"]=1000
        self.assertFalse(regress(self.good,clone,max_p95_ms=10)["passed"])

    def test_regression_rejects_different_case_selection(self):
        small=run_suite(self.manifest,baseline,select_cases=["invoice"])
        with self.assertRaises(ValueError):regress(self.good,small)

    def test_fingerprint_changes_when_sources_change(self):
        manifest=generate_suite(self.root/"fingerprint")
        first=run_suite(manifest,baseline,select_cases=["invoice"])
        file=manifest.parent/"pdfs/invoice.pdf"
        file.write_bytes(file.read_bytes()+b"\n")
        second=run_suite(manifest,baseline,select_cases=["invoice"])
        self.assertNotEqual(first["suite_fingerprint"],second["suite_fingerprint"])
        with self.assertRaises(ValueError):regress(first,second)

    def test_comparison_same_fingerprints(self):
        both=compare_runs(self.manifest,{"good":baseline,"bad":demo_bad},select_cases=["invoice"])
        self.assertEqual(len({r["suite_fingerprint"] for r in both["runs"]}),1)

    def test_mutation_audit_calls_adapter_once_per_case(self):
        calls=[]
        def extract(case):
            calls.append(case.id);return baseline(case)
        r=mutation_audit(self.manifest,extract)
        self.assertTrue(r["passed"]);self.assertEqual(len(calls),15)
        self.assertGreater(r["summary"]["mutations_total"],200)
        self.assertEqual(r["summary"]["mutations_survived"],0)
        self.assertIn("swap-context",r["by_type"])

    def test_mutation_skips_bad_baseline(self):
        r=mutation_audit(self.manifest,demo_bad)
        self.assertFalse(r["passed"]);self.assertEqual(len(r["skipped_cases"]),15)

    def test_mutation_limit(self):
        r=mutation_audit(self.manifest,baseline,limit=3)
        self.assertEqual(r["summary"]["mutations_total"],3)
        self.assertTrue(r["summary"]["truncated"])

    def test_report_formats_and_redaction(self):
        out=write_reports(self.bad,self.root/"report")
        self.assertIn("citation.context",out["csv"].read_text())
        self.assertNotIn("Fictional Cedar Studio",out["json"].read_text())
        self.assertEqual(read_run_report(out["json"])["suite_fingerprint"],self.bad["suite_fingerprint"])
        analysis=write_analysis(regress(self.good,self.bad),self.root/"analysis")
        self.assertIn("Regression analysis",analysis["html"].read_text())
        self.assertIn("regressed",analysis["csv"].read_text())
        self.assertEqual(csv_safe("=HYPERLINK(1)"),"'=HYPERLINK(1)")

    def test_scan_real_ocr(self):
        try:check_ocr_available()
        except RuntimeError:self.skipTest("Optional local OCR dependencies missing")
        manifest=generate_suite(self.root/"scanned",profile="advanced",include_scan=True)
        off=run_suite(manifest,baseline,select_cases=["scanned_invoice"])
        on=run_suite(manifest,baseline,select_cases=["scanned_invoice"],ocr=True)
        self.assertFalse(off["passed"]);self.assertTrue(on["passed"])
        self.assertEqual(on["summary"]["ocr_pages"],1)
        self.assertEqual(on["summary"]["fields_passed"],3)
