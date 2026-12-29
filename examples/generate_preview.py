"""Build a portable read-only Workbench preview from real completed fixture runs."""
from __future__ import annotations
import argparse
import base64
import json
from importlib.resources import files
from pathlib import Path
import tempfile

from doctestkit import generate_suite
from doctestkit.workbench import Workbench

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination")
    parser.add_argument("--include-scan",action="store_true")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        manifest=generate_suite(root/"suite",profile="advanced",include_scan=args.include_scan)
        wb=Workbench(manifest,root/"workspace",ocr=args.include_scan)
        selected=[c.id for c in wb.suite.cases]
        def run(mode,adapters,label):
            return wb.execute({"mode":mode,"adapters":adapters,"label":label,"cases":selected})
        good=run("run",["baseline"],"Reference evaluation")
        bad=run("run",["demo-bad"],"Fault-injected extraction")
        comparison=run("compare",["baseline","demo-bad"],"Adapter comparison")
        mutation=run("mutate",["baseline"],"Mutation coverage")
        diff=wb.regression({"baseline":good["id"],"candidate":bad["id"],"label":"Regression detection","require_clean":True})
        all_results=[good,bad,comparison,mutation,diff]
        state=wb.state();state.pop("token",None);state["busy"]=False
        assets={}
        def attach(key,path):assets[key]=base64.b64encode(path.read_bytes()).decode("ascii")
        for case in wb.suite.cases:
            for d in case.documents:attach("pdf/"+case.id+"/"+d.id,wb.pdf(case.id,d.id))
        for item in all_results:
            for fmt in ("html","json","csv","xml"):
                try:attach("export/"+item["id"]+"/"+fmt,wb.export(item["id"],fmt))
                except FileNotFoundError:pass
        payload={"state":state,"reports":{item["id"]:item["report"] for item in all_results},"assets":assets}
        web=files("doctestkit")/"web"
        html=(web/"index.html").read_text(encoding="utf-8")
        css=(web/"style.css").read_text(encoding="utf-8")
        js=(web/"app.js").read_text(encoding="utf-8")
        embedded=json.dumps(payload,ensure_ascii=False,separators=(",",":"),allow_nan=False).replace("<","\\u003c")
        html=html.replace('<link rel="stylesheet" href="/style.css">',"<style>"+css+"</style>")
        html=html.replace('<script src="/app.js" defer></script>',"")
        html=html.replace("</body>",'<script type="application/json" id="recorded-preview">'+embedded+'</script><script>'+js.replace("</script","<\\/script")+"</script></body>")
        html=html.replace("<title>DocTestKit Workbench</title>","<title>DocTestKit | Recorded Workbench Preview</title>")
        output=Path(args.destination);output.parent.mkdir(parents=True,exist_ok=True);output.write_text(html,encoding="utf-8")
        print("Recorded evaluations:",good["report"]["summary"],bad["report"]["summary"])
        print("Mutation audit:",mutation["report"]["summary"])
        print("Regression detection:",diff["report"]["summary"])
        print(output)
if __name__=="__main__":main()
