"""Export example extraction results, then evaluate them using the JSON adapter."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from doctestkit import run_suite
from .custom_adapter import extract

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest"); p.add_argument("directory")
    args=p.parse_args()
    root=Path(args.directory); root.mkdir(parents=True,exist_ok=True)
    if any(root.iterdir()):
        p.error("Output directory must be empty")
    def export(case):
        result=extract(case)
        (root/(case.id+".json")).write_text(json.dumps(result,indent=2),encoding="utf-8")
        return result
    report=run_suite(args.manifest,export,adapter_name="example-export")
    print(report["summary"])
    return 0 if report["passed"] else 1

if __name__=="__main__":
    raise SystemExit(main())
