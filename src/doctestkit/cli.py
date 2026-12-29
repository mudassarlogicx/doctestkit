"""Command-line entrypoint with predictable CI exit codes."""
from __future__ import annotations
import argparse
import sys

from .adapters import get_adapter
from .analysis_tools import mutation_audit, read_run_report, regress
from .fixtures import generate_suite
from .runner import run_suite, compare_runs, validate_matchers
from .reporting import write_reports, write_analysis
from .suite import load_suite

def _ocr_flags(parser):
    parser.add_argument("--ocr",action="store_true",help="Use local Tesseract on image-only/empty-text pages (requires [ocr] extra)")
    parser.add_argument("--ocr-language",default="eng",help="Tesseract language code (default eng)")

def _arguments():
    parser=argparse.ArgumentParser(prog="doctestkit",description="Document AI testing, evidence validation and regression analysis.")
    parser.add_argument("--version",action="version",version="DocTestKit 0.2.0")
    sub=parser.add_subparsers(dest="command",required=True)
    init=sub.add_parser("init",help="Generate synthetic PDFs and a manifest in an empty directory")
    init.add_argument("destination")
    init.add_argument("--include-broken",action="store_true",help="Add a deliberately truncated PDF")
    init.add_argument("--profile",choices=["classic","advanced"],default="classic")
    init.add_argument("--include-scan",action="store_true",help="Include an image-only PDF (requires OCR dependencies)")
    schema=sub.add_parser("schema",help="Print a JSON Schema for the manifest or adapter result")
    schema.add_argument("kind",choices=["manifest","result"])
    validate=sub.add_parser("validate",help="Validate suite structure (not PDF contents)")
    validate.add_argument("manifest")
    for name in ("run","compare","mutate"):
        cmd=sub.add_parser(name,help={"run":"Run test suite","compare":"Compare multiple adapters","mutate":"Audit failure detection with injected mutations"}[name])
        cmd.add_argument("manifest")
        cmd.add_argument("--adapter",default=None if name=="compare" else "baseline",
                         action="append" if name=="compare" else "store",required=name=="compare",
                         help="baseline, demo-bad, json:DIR, python:MODULE:FUNCTION, openai:MODEL")
        cmd.add_argument("--out",default=f"doctestkit-{name}-report",help="Report directory")
        cmd.add_argument("--case",action="append",dest="cases",help="Limit to a case ID; repeatable")
        if name!="mutate":
            cmd.add_argument("--show-values",action="store_true",help="Include raw expected/actual values and quotes in JSON/HTML")
        else:
            cmd.add_argument("--limit",type=int,default=500,help="Maximum injected mutations")
        cmd.add_argument("--allow-remote",action="store_true",help="Explicitly allow OpenAI adapter to transmit extracted text")
        _ocr_flags(cmd)
    diff=sub.add_parser("regress",help="Compare saved run reports against an identical input fingerprint")
    diff.add_argument("baseline");diff.add_argument("candidate")
    diff.add_argument("--out",default="doctestkit-regression-report")
    diff.add_argument("--require-clean",action="store_true",help="Also require candidate to pass every case")
    diff.add_argument("--max-p95-ms",type=float,help="Optional absolute adapter p95 latency gate")
    serve=sub.add_parser("serve",help="Start local interactive Workbench (loopback only)")
    serve.add_argument("manifest",nargs="?",help="Suite JSON; omit to use generated advanced demo")
    serve.add_argument("--workspace",default=".doctestkit",help="Local workbench demo and run history directory")
    serve.add_argument("--port",type=int,default=8765)
    serve.add_argument("--adapter",action="append",help="Register additional trusted adapter; repeatable")
    serve.add_argument("--allow-remote",action="store_true",help="Allow registered OpenAI adapters to transmit page text")
    serve.add_argument("--show-values",action="store_true",help="Allow expected/actual values and PDF quote details in workbench history")
    serve.add_argument("--open",action="store_true",help="Open local URL in default browser")
    _ocr_flags(serve)
    return parser

def _print_run(report):
    s=report["summary"]
    print(f'{report["adapter"]}: {s["cases_passed"]}/{s["cases_total"]} cases passed | '
          f'{s["fields_passed"]}/{s["fields_total"]} fields verified | {s["checks_passed"]}/{s["checks_total"]} checks passed')
    print(f'  Citations {s["citations_passed"]}/{s["citations_total"]} | p95 adapter {s["p95_adapter_ms"]:.2f} ms | OCR pages {s["ocr_pages"]}')
    for case in report["cases"]:
        if not case["passed"]:
            print(f'  FAIL {case["id"]}')
            for check in case["checks"]:
                if not check["passed"]:
                    context=check.get("field",check.get("document",check.get("constraint","")))
                    print(f'    {check["code"]} {context}: {check["message"]}')

def main(argv=None):
    args=_arguments().parse_args(argv)
    try:
        if args.command=="init":
            manifest=generate_suite(args.destination,include_broken=args.include_broken,profile=args.profile,include_scan=args.include_scan)
            print(f"Created {manifest}")
            return 0
        if args.command=="schema":
            import json
            from .models import Suite,ExtractionResult
            model=Suite if args.kind=="manifest" else ExtractionResult
            print(json.dumps(model.model_json_schema(),indent=2))
            return 0
        if args.command=="validate":
            suite=load_suite(args.manifest);validate_matchers(suite)
            print(f"Valid manifest: {suite.name} ({len(suite.cases)} cases)")
            return 0
        if args.command=="serve":
            from .workbench import serve
            return serve(args)
        if args.command=="regress":
            report=regress(read_run_report(args.baseline),read_run_report(args.candidate),require_clean=args.require_clean,max_p95_ms=args.max_p95_ms)
            outputs=write_analysis(report,args.out)
            print(f'Regression analysis: {report["summary"]["regressions"]} new failures, {report["summary"]["fixes"]} fixes.')
        else:
            kwargs={"select_cases":args.cases,"ocr":args.ocr,"ocr_language":args.ocr_language}
            if args.command=="mutate":
                report=mutation_audit(args.manifest,get_adapter(args.adapter,allow_remote=args.allow_remote),adapter_name=args.adapter,limit=args.limit,**kwargs)
                outputs=write_analysis(report,args.out)
                s=report["summary"];print(f'Mutation audit: {s["mutations_detected"]}/{s["mutations_total"]} detected; {len(report["skipped_cases"])} baseline cases skipped.')
            else:
                kwargs["show_values"]=args.show_values
                if args.command=="run":
                    report=run_suite(args.manifest,get_adapter(args.adapter,allow_remote=args.allow_remote),adapter_name=args.adapter,**kwargs)
                    _print_run(report)
                else:
                    if len(set(args.adapter))!=len(args.adapter):raise ValueError("duplicate adapter specification")
                    adapters={s:get_adapter(s,allow_remote=args.allow_remote) for s in args.adapter}
                    report=compare_runs(args.manifest,adapters,**kwargs)
                    for run in report["runs"]:_print_run(run)
                outputs=write_reports(report,args.out)
        print("Reports: "+", ".join(str(v) for v in outputs.values()))
        return 0 if report["passed"] else 1
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        from pydantic import ValidationError
        if isinstance(exc,ValidationError):
            print(f"Invalid manifest or data ({exc.error_count()} schema errors). See docs/manifest.md.",file=sys.stderr)
        elif isinstance(exc,ValueError):
            print(f"Configuration error: {exc}",file=sys.stderr)
        elif isinstance(exc,RuntimeError) and str(exc) in {"Tesseract executable is required for OCR","Install DocTestKit with the [ocr] extra"}:
            print(f"Configuration error: {exc}",file=sys.stderr)
        else:
            print(f"Configuration or I/O error ({type(exc).__name__}).",file=sys.stderr)
        return 2

if __name__=="__main__":
    raise SystemExit(main())
