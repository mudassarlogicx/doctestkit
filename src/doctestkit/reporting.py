"""Machine-readable JSON, JUnit XML and standalone accessible HTML reports."""
from __future__ import annotations
import html
import csv
import json
from pathlib import Path
import xml.etree.ElementTree as ET

CSS = """
:root{color-scheme:light;--ink:#13243a;--dim:#526578;--line:#dce5ed;--green:#127048;--red:#b83242;--blue:#1e5cb3;--bg:#f0f4f8}
*{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,-apple-system,Segoe UI,sans-serif}
main{max-width:1120px;margin:auto;padding:32px 24px 52px} header{background:#14233c;color:white;padding:32px;border-radius:18px;margin-bottom:24px}
header p{color:#bdcbe1;margin:5px 0 0} h1{font-size:clamp(24px,4vw,36px);line-height:1.15;margin:8px 0} h2{font-size:22px;margin:22px 0 12px} h3{margin:0;font-size:17px}
.brand{font-size:14px;letter-spacing:.04em;font-weight:700;color:#99e4c5}.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:16px 0 24px}
.metric,section{background:white;border:1px solid var(--line);border-radius:14px;padding:18px}.metric small{display:block;color:var(--dim);font-weight:600}.metric strong{display:block;font-size:28px;font-variant-numeric:tabular-nums}
.pass{color:var(--green);background:#e8f6ef}.fail{color:var(--red);background:#fcebed}.pill{font-weight:700;padding:3px 9px;border-radius:20px;font-size:12px;white-space:nowrap}.headerline{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
details{background:white;border:1px solid var(--line);border-radius:12px;margin:9px 0;padding:15px 17px}summary{cursor:pointer;font-weight:650}summary .pill{margin-right:8px}
p.meta{color:var(--dim);margin:7px 0;font-size:14px} table{border-collapse:collapse;width:100%;min-width:540px} .scroll{overflow-x:auto} th,td{padding:9px 11px;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}th{font-size:12px;color:var(--dim);background:#f5f8fb} td pre{white-space:pre-wrap;overflow-wrap:anywhere;margin:3px 0;font-size:12px}code{overflow-wrap:anywhere;color:#304768}
footer{font-size:13px;color:var(--dim);margin-top:24px}.solong{overflow-wrap:anywhere}.rowbad{background:#fff8f8}.bar{height:7px;background:#e1e9ef;border-radius:9px;overflow:hidden;margin-top:8px}.bar span{height:100%;display:block;background:var(--green)} @media(max-width:600px){main{padding:15px}header{padding:22px}section{padding:12px}} @media print{body{background:white}header,section,details,.metric{break-inside:avoid}}
"""

def esc(value):
    return html.escape(str(value), quote=True)

def pill(passed):
    return '<span class="pill '+('pass">PASS' if passed else 'fail">FAIL')+'</span>'

def _metrics(report):
    s = report["summary"]
    metrics = [("Cases passed",f'{s["cases_passed"]}/{s["cases_total"]}'),
               ("Fields verified",f'{s["fields_passed"]}/{s["fields_total"]}'),
               ("Checks passed",f'{s["checks_passed"]}/{s["checks_total"]}'),
               ("Citations verified",f'{s.get("citations_passed",0)}/{s.get("citations_total",0)}'),
               ("p95 adapter time",f'{s.get("p95_adapter_ms",0):.2f} ms')]
    return '<div class="metrics">'+"".join(f'<div class="metric"><small>{esc(k)}</small><strong>{esc(v)}</strong></div>' for k,v in metrics)+'</div>'

def _run_body(report):
    out = [f'<div class="headerline"><h2 class="solong">{esc(report["adapter"])}</h2>{pill(report["passed"])}</div>', _metrics(report)]
    for case in report["cases"]:
        label = f'{esc(case["id"])} · {case["fields_passed"]}/{case["fields_total"]} fields'
        out.append(f'<details {"open" if not case["passed"] else ""}><summary>{pill(case["passed"])} {label}</summary>'
                   f'<p class="meta">{esc(case["description"])} | {case["adapter_ms"]:.2f} ms adapter time</p>'
                   '<div class="scroll"><table><thead><tr><th>Status</th><th>Check</th><th>Field / document</th><th>Result</th></tr></thead><tbody>')
        for c in sorted(case["checks"], key=lambda c:c["passed"]):
            details = esc(c["message"])
            if "values" in c:
                details += '<pre>'+esc(json.dumps(c["values"],ensure_ascii=False,indent=2))+'</pre>'
            out.append(f'<tr class="{"" if c["passed"] else "rowbad"}"><td>{pill(c["passed"])}</td><td><code>{esc(c["code"])}</code></td>'
                       f'<td>{esc(c.get("field",c.get("document",c.get("constraint","—"))))}</td><td>{details}</td></tr>')
        out.append('</tbody></table></div></details>')
    return "".join(out)

def render_html(report):
    comparison = report["kind"] == "comparison"
    title = "Adapter comparison" if comparison else "Extraction test report"
    out = ['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
           f'<title>DocTestKit | {title}</title><style>{CSS}</style></head><body><main><header><div class="brand">DocTestKit</div>'
           f'<h1>{title}</h1><p>{esc(report["suite"])}</p><p>{esc(report["created_at"])}</p></header>']
    if comparison:
        runs = report["runs"]
        out.append('<section><h3>Comparison overview</h3><div class="scroll"><table><thead><tr>'
                   '<th>Adapter</th><th>Status</th><th>Cases</th><th>Fields</th><th>Adapter time</th></tr></thead><tbody>')
        for r in runs:
            s=r["summary"]; ratio=round(100*s["fields_passed"]/max(1,s["fields_total"]))
            out.append(f'<tr><td>{esc(r["adapter"])}</td><td>{pill(r["passed"])}</td>'
                       f'<td>{s["cases_passed"]}/{s["cases_total"]}</td><td>{s["fields_passed"]}/{s["fields_total"]}'
                       f'<div class="bar" aria-hidden="true"><span style="width:{ratio}%"></span></div></td><td>{s["adapter_ms"]/1000:.2f} s</td></tr>')
        out.append('</tbody></table></div></section>')
        for run in runs:
            out.append(_run_body(run))
    else:
        out.append(_run_body(report))
    out.append('<footer>Deterministic checks against declared expectations; results are not a guarantee of general extraction accuracy. '
               'Adapter time excludes PDF parsing. Values and quotes are omitted unless explicitly requested.</footer></main></body></html>')
    return "".join(out)

def render_junit(report):
    reports = report["runs"] if report["kind"] == "comparison" else [report]
    root = ET.Element("testsuites")
    for r in reports:
        s = r["summary"]
        suite = ET.SubElement(root,"testsuite",name=r["adapter"],tests=str(s["cases_total"]),
                              failures=str(s["cases_failed"]),errors="0",time=str(s["duration_ms"]/1000))
        for c in r["cases"]:
            node = ET.SubElement(suite,"testcase",classname=r["adapter"],name=c["id"],time=str(c["duration_ms"]/1000))
            if not c["passed"]:
                failed=[v for v in c["checks"] if not v["passed"]]
                fail=ET.SubElement(node,"failure",message=f"{len(failed)} checks failed")
                fail.text="\n".join(f'{v["code"]} {v.get("field",v.get("document",v.get("constraint","")))}: {v["message"]}' for v in failed)
    root.set("tests",str(sum(r["summary"]["cases_total"] for r in reports)))
    root.set("failures",str(sum(r["summary"]["cases_failed"] for r in reports)))
    return ET.tostring(root,encoding="unicode",xml_declaration=True)

def write_reports(report, destination):
    root = Path(destination)
    root.mkdir(parents=True,exist_ok=True)
    outputs = {"json":root/"report.json","html":root/"report.html","junit":root/"junit.xml"}
    outputs["json"].write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf-8")
    outputs["html"].write_text(render_html(report),encoding="utf-8")
    outputs["junit"].write_text(render_junit(report),encoding="utf-8")
    failures=root/"failures.csv"
    runs = report["runs"] if report["kind"]=="comparison" else [report]
    with failures.open("w", encoding="utf-8", newline="") as stream:
        writer=csv.writer(stream)
        writer.writerow(["adapter","case","check","field","document","constraint","message"])
        for run in runs:
            for case in run["cases"]:
                for check in case["checks"]:
                    if not check["passed"]:
                        writer.writerow([csv_safe(v) for v in [run["adapter"],case["id"],check["code"],check.get("field",""),check.get("document",""),check.get("constraint",""),check["message"]]])
    outputs["csv"]=failures
    return outputs


def csv_safe(value):
    text=str(value)
    # Prevent formula interpretation if a report is opened in a spreadsheet.
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) or text.startswith(("\t","\r","\n")) else text

def render_analysis(report):
    kind=report["kind"]
    title="Mutation audit" if kind=="mutation" else "Regression analysis"
    out=['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
         f'<title>DocTestKit | {title}</title><style>{CSS}</style></head><body><main><header><div class="brand">DocTestKit</div>'
         f'<h1>{title}</h1><p>{esc(report["suite"])}</p><p>{esc(report["created_at"])}</p></header>']
    out.append(f'<div class="headerline"><h2>Analysis result</h2>{pill(report["passed"])}</div><div class="metrics">')
    for k,v in report["summary"].items():
        out.append(f'<div class="metric"><small>{esc(k.replace("_"," ").title())}</small><strong>{esc(v)}</strong></div>')
    out.append('</div>')
    if kind=="mutation":
        out.append('<section><h3>Mutation coverage by type</h3><div class="scroll"><table><thead><tr><th>Mutation</th><th>Detected / total</th></tr></thead><tbody>')
        for name,stats in report["by_type"].items():
            out.append(f'<tr><td>{esc(name)}</td><td>{stats["detected"]}/{stats["total"]}</td></tr>')
        out.append('</tbody></table></div></section>')
        if report["skipped_cases"]:
            out.append('<p class="meta">Skipped baseline failures: '+esc(", ".join(report["skipped_cases"]))+'</p>')
        out.append('<h2>Injected cases</h2><section><div class="scroll"><table><thead><tr><th>Detection</th><th>Case</th><th>Field</th><th>Mutation</th><th>Failed checks</th></tr></thead><tbody>')
        for item in report["mutations"]:
            out.append(f'<tr><td>{pill(item["detected"])}</td><td>{esc(item["case"])}</td><td>{esc(item["field"])}</td><td>{esc(item["mutation"])}</td><td>{esc(", ".join(item["failed_checks"]))}</td></tr>')
    else:
        out.append(f'<p>{esc(report["baseline"])} → {esc(report["candidate"])}</p><section><h3>Release gates</h3>')
        for gate in report["gates"]:
            out.append(f'<p>{pill(gate["passed"])} {esc(gate["name"])}</p>')
        out.append('</section><h2>Changed results</h2><section><div class="scroll"><table><thead><tr><th>Status</th><th>Case</th><th>Scope</th><th>Result</th><th>Subject</th></tr></thead><tbody>')
        for item in report["changes"]:
            out.append(f'<tr><td>{pill(item["status"]=="fixed")} {esc(item["status"])}</td><td>{esc(item["case"])}</td><td>{esc(item["scope"])}</td><td>{esc(item["name"])}</td><td>{esc(item.get("subject",""))}</td></tr>')
    out.append('</tbody></table></div></section><footer>Fixture-specific results, not a general accuracy or production reliability guarantee.</footer></main></body></html>')
    return "".join(out)

def write_analysis(report,destination):
    root=Path(destination);root.mkdir(parents=True,exist_ok=True)
    outputs={"json":root/"report.json","html":root/"report.html","csv":root/"analysis.csv"}
    outputs["json"].write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf-8")
    outputs["html"].write_text(render_analysis(report),encoding="utf-8")
    rows=report["mutations"] if report["kind"]=="mutation" else report["changes"]
    columns=["case","field","mutation","detected","failed_checks"] if report["kind"]=="mutation" else ["case","scope","name","subject","status"]
    with outputs["csv"].open("w",encoding="utf-8",newline="") as stream:
        writer=csv.writer(stream);writer.writerow(columns)
        for row in rows:
            writer.writerow([csv_safe(", ".join(row.get(k,[])) if isinstance(row.get(k),list) else row.get(k,"")) for k in columns])
    return outputs
