import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

from doctestkit import run_suite, compare_runs, generate_suite
from doctestkit.adapters import baseline, demo_bad, json_adapter, get_adapter
from doctestkit.models import Suite
from doctestkit.reporting import write_reports, render_html
from doctestkit.suite import load_suite, read_document, resolve_document

class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.manifest = generate_suite(cls.root/"normal")
        cls.broken = generate_suite(cls.root/"broken",include_broken=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_baseline_all_pass(self):
        r = run_suite(self.manifest, baseline)
        self.assertTrue(r["passed"])
        self.assertEqual(r["summary"]["cases_passed"],6)
        self.assertEqual(r["summary"]["fields_passed"],21)
        self.assertEqual(r["summary"]["checks_passed"],165)

    def test_bad_adapter_every_case_fails(self):
        r = run_suite(self.manifest,demo_bad)
        self.assertFalse(r["passed"])
        self.assertEqual(r["summary"]["cases_failed"],6)
        codes={c["code"] for case in r["cases"] for c in case["checks"] if not c["passed"]}
        self.assertTrue({"field.value","citation.target","citation.quote","citation.value","citation.present"} <= codes)

    def test_missing_page(self):
        r=run_suite(self.broken,baseline,select_cases=["truncated_document"])
        bad={c["code"] for c in r["cases"][0]["checks"] if not c["passed"]}
        self.assertEqual(bad,{"document.page_count","document.page_marker"})

    def test_adapter_never_receives_expectations(self):
        def inspect(case):
            self.assertFalse(hasattr(case,"expected"))
            self.assertFalse(hasattr(case,"manifest"))
            self.assertFalse(hasattr(case,"page_markers"))
            return baseline(case)
        self.assertTrue(run_suite(self.manifest,inspect)["passed"])

    def test_unknown_case(self):
        with self.assertRaises(ValueError):
            run_suite(self.manifest,baseline,select_cases=["nonexistent"])

    def test_abort_on_unreadable_document(self):
        original=self.manifest.read_text()
        raw=json.loads(original); raw["cases"][0]["documents"][0]["path"]="missing.pdf"
        path=self.manifest.parent/"missing-test.json"
        path.write_text(json.dumps(raw))
        def should_not_run(case):
            self.fail("adapter must not execute when document is missing")
        r=run_suite(path,should_not_run,select_cases=["invoice"])
        self.assertFalse(r["passed"])
        self.assertTrue(any(c["code"]=="adapter.skipped" for c in r["cases"][0]["checks"]))

    def test_extra_missing_fields(self):
        def faulty(case):
            result=baseline(case).model_dump()
            result["fields"].pop("vendor")
            result["fields"]["unexpected"]={"value":None,"citation":None}
            return result
        r=run_suite(self.manifest,faulty,select_cases=["invoice"])
        codes={c["code"] for c in r["cases"][0]["checks"] if not c["passed"]}
        self.assertEqual(codes,{"fields.unexpected","field.present"})

    def test_invalid_adapter_response(self):
        r=run_suite(self.manifest,lambda _:{"fields":{"bad":{"value":[1],"citation":None}}},select_cases=["invoice"])
        self.assertFalse(r["passed"])
        self.assertEqual(r["summary"]["fields_passed"],0)

    def test_adapter_error_redaction(self):
        def fail(case):
            raise RuntimeError("SECRET-TOKEN-123")
        r=run_suite(self.manifest,fail,select_cases=["invoice"])
        self.assertNotIn("SECRET-TOKEN-123",json.dumps(r))
        self.assertFalse(r["passed"])

    def test_default_report_hides_values_and_quotes(self):
        r=run_suite(self.manifest,baseline)
        self.assertNotIn("DTK-INV-104",json.dumps(r))
        self.assertNotIn("Fictional Cedar Studio",render_html(r))

    def test_explicit_show_values(self):
        r=run_suite(self.manifest,baseline,show_values=True)
        self.assertIn("DTK-INV-104",json.dumps(r))

    def test_html_escaping(self):
        r=run_suite(self.manifest,baseline,adapter_name="<script>alert(1)</script>",show_values=True)
        page=render_html(r)
        self.assertNotIn("<script>",page)
        self.assertIn("&lt;script&gt;",page)

    def test_junit_and_json_and_html(self):
        r=compare_runs(self.manifest,{"baseline":baseline,"bad":demo_bad})
        out=write_reports(r,self.root/"comparison")
        junit=ElementTree.parse(out["junit"]).getroot()
        self.assertEqual(junit.get("tests"),"12")
        self.assertEqual(junit.get("failures"),"6")
        self.assertEqual(json.loads(out["json"].read_text())["kind"],"comparison")
        self.assertIn("Comparison overview",out["html"].read_text())

    def test_json_adapter_round_trip(self):
        root=self.root/"exported-results"; root.mkdir(exist_ok=True)
        def write(case):
            result=baseline(case)
            (root/(case.id+".json")).write_text(result.model_dump_json())
            return result
        run_suite(self.manifest,write)
        self.assertTrue(run_suite(self.manifest,json_adapter(root))["passed"])

    def test_compare_requires_two(self):
        with self.assertRaises(ValueError):
            compare_runs(self.manifest,{"baseline":baseline})

    def test_path_traversal_and_non_pdf(self):
        for path in ("../escape.pdf","/tmp/file.pdf","C:/file.pdf","pdfs\\invoice.pdf","suite.json"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                resolve_document(self.manifest.parent,path)

    def test_symlink_escape(self):
        outside=self.root/"outside.pdf"
        outside.write_bytes((self.manifest.parent/"pdfs/invoice.pdf").read_bytes())
        alias=self.manifest.parent/"pdfs/escape-link.pdf"
        try:
            alias.symlink_to(outside)
        except (OSError,NotImplementedError):
            self.skipTest("symlinks not available")
        with self.assertRaises(ValueError):
            resolve_document(self.manifest.parent,"pdfs/escape-link.pdf")

    def test_manifest_rejects_unknown_citation(self):
        raw=json.loads(self.manifest.read_text())
        raw["cases"][0]["expected"]["invoice_id"]["citation"]["document_id"]="unknown"
        with self.assertRaises(ValueError):
            Suite.model_validate(raw)

    def test_manifest_rejects_extra(self):
        raw=json.loads(self.manifest.read_text()); raw["unknown"]=True
        with self.assertRaises(ValueError):
            Suite.model_validate(raw)

    def test_manifest_rejects_duplicate_cases(self):
        raw=json.loads(self.manifest.read_text()); raw["cases"].append(raw["cases"][0])
        with self.assertRaises(ValueError):
            Suite.model_validate(raw)

    def test_manifest_rejects_invalid_matcher_reference(self):
        raw=json.loads(self.manifest.read_text())
        raw["cases"][0]["expected"]["invoice_date"]["value"]="not-a-date"
        path=self.manifest.parent/"bad-date.json"; path.write_text(json.dumps(raw))
        with self.assertRaises(ValueError):
            run_suite(path,baseline)

    def test_generator_refuses_overwrite(self):
        with self.assertRaises(ValueError):
            generate_suite(self.manifest.parent)

    def test_deterministic_pdf_generation(self):
        second=generate_suite(self.root/"repeat")
        original=self.manifest.parent/"pdfs/invoice.pdf"
        self.assertEqual(original.read_bytes(),(second.parent/"pdfs/invoice.pdf").read_bytes())
        self.assertEqual(self.manifest.read_bytes(),second.read_bytes())

    def test_remote_opt_in(self):
        with self.assertRaises(ValueError):
            get_adapter("openai:example")

    def cli(self, *args):
        return subprocess.run([sys.executable,"-m","doctestkit",*map(str,args)],capture_output=True,text=True)

    def test_cli_pass_and_fail_codes(self):
        self.assertEqual(self.cli("run",self.manifest,"--out",self.root/"cli-pass").returncode,0)
        self.assertEqual(self.cli("run",self.manifest,"--adapter","demo-bad","--out",self.root/"cli-fail").returncode,1)
        self.assertEqual(self.cli("run",self.manifest,"--adapter","invalid").returncode,2)

    def test_cli_validate_and_schema(self):
        self.assertEqual(self.cli("validate",self.manifest).returncode,0)
        r=self.cli("schema","manifest")
        self.assertEqual(r.returncode,0)
        self.assertIn("properties",json.loads(r.stdout))

    def test_blank_page_detection(self):
        from pypdf import PdfWriter
        root=self.root/"blank-fixture"; root.mkdir()
        writer=PdfWriter(); writer.add_blank_page(width=500,height=300)
        writer.write(root/"blank.pdf")
        raw=json.loads(self.manifest.read_text())
        case=raw["cases"][0]; case["documents"][0]={"id":"invoice","path":"blank.pdf","expected_pages":1}
        raw["cases"]=[case]; path=root/"suite.json"; path.write_text(json.dumps(raw))
        r=run_suite(path,baseline)
        self.assertTrue(any(c["code"]=="document.text" and not c["passed"] for c in r["cases"][0]["checks"]))
