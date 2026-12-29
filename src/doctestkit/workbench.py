"""Local-only web workbench. Trusted suite + registered adapters; no uploads or shell access."""
from __future__ import annotations
import json
import re
import secrets
import threading
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from urllib.parse import urlsplit

from .adapters import get_adapter
from .analysis_tools import mutation_audit, regress
from .fixtures import generate_suite
from .reporting import write_analysis, write_reports
from .runner import compare_runs, run_suite, validate_matchers
from .suite import load_suite, resolve_document, MAX_PDF_BYTES

ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
MAX_BODY = 64_000
MAX_HISTORY = 100
MAX_REPORT = 25 * 1024 * 1024


class Workbench:
    """Persist complete reports and expose only pre-registered adapter names."""
    def __init__(self, manifest, workspace, *, adapters=None, ocr=False, ocr_language="eng", show_values=False):
        self.manifest = Path(manifest).resolve()
        self.workspace = Path(workspace).resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.history = self.workspace/"history"
        self.history.mkdir(exist_ok=True)
        self.suite = load_suite(self.manifest)
        validate_matchers(self.suite)
        self.adapters = adapters or {"baseline":get_adapter("baseline"),"demo-bad":get_adapter("demo-bad")}
        self.ocr = ocr
        self.ocr_language = ocr_language
        self.show_values = show_values
        self.token = secrets.token_urlsafe(32)
        self.lock = threading.Lock()
        if ocr:
            from .ocr import check_ocr_available
            check_ocr_available(ocr_language)

    def _entry(self, run_id):
        if not isinstance(run_id,str) or not ID_PATTERN.fullmatch(run_id):
            raise ValueError("invalid history ID")
        path = self.history/run_id
        if path.is_symlink() or not path.is_dir():
            raise FileNotFoundError("history entry not found")
        return path

    def get_report(self, run_id):
        path = self._entry(run_id)/"report.json"
        if path.is_symlink() or not path.is_file():
            raise FileNotFoundError("report not found")
        if path.stat().st_size > MAX_REPORT:
            raise ValueError("stored report is too large")
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data,dict):
            raise ValueError("invalid stored report")
        return data

    def list_history(self):
        entries = []
        candidates = [p for p in self.history.iterdir() if ID_PATTERN.fullmatch(p.name) and p.is_dir() and not p.is_symlink()]
        candidates.sort(key=lambda p:p.stat().st_mtime,reverse=True)
        for directory in candidates[:MAX_HISTORY]:
            try:
                r=self.get_report(directory.name)
                item={"id":directory.name,"kind":r["kind"],"created_at":r["created_at"],"passed":r["passed"],
                      "label":r.get("label",""),"suite":r.get("suite",""),
                      "adapter":r.get("adapter",r.get("candidate","")),
                      "summary":r.get("summary",{}),"suite_fingerprint":r.get("suite_fingerprint","")}
                if r["kind"]=="comparison":
                    item["adapter"]=" vs ".join(v["adapter"] for v in r["runs"])
                entries.append(item)
            except (OSError,ValueError,KeyError,TypeError):
                continue
        return entries

    def state(self):
        return {"token":self.token,"suite":self.suite.name,"ocr":self.ocr,"ocr_language":self.ocr_language,
                "show_values":self.show_values,"busy":self.lock.locked(),
                "adapters":[{"name":k,"remote":k.startswith("openai:")} for k in self.adapters],
                "cases":[{"id":c.id,"description":c.description,"tags":c.tags,"fields":list(c.fields.keys()),
                          "documents":[{"id":d.id,"pages":d.expected_pages} for d in c.documents],
                          "constraints":len(c.constraints)} for c in self.suite.cases],
                "history":self.list_history()}

    def _persist(self, report, label):
        run_id=uuid.uuid4().hex
        # UUID-generated paths are never derived from user-provided filenames.
        report["label"]=label
        directory=self.history/run_id
        directory.mkdir(mode=0o700)
        if report["kind"] in ("run","comparison"):
            write_reports(report,directory)
        else:
            write_analysis(report,directory)
        return {"id":run_id,"report":report}

    @staticmethod
    def _label(data):
        label=data.get("label","")
        if not isinstance(label,str) or len(label)>100 or any(ord(c)<32 for c in label):
            raise ValueError("invalid run label")
        return label.strip()

    def execute(self, data):
        if not isinstance(data,dict):
            raise ValueError("invalid run request")
        mode=data.get("mode")
        names=data.get("adapters",[])
        cases=data.get("cases",[])
        if not isinstance(names,list) or any(not isinstance(n,str) or n not in self.adapters for n in names) or len(set(names))!=len(names):
            raise ValueError("choose registered adapters only")
        if not isinstance(cases,list) or not cases or any(not isinstance(c,str) or c not in {s.id for s in self.suite.cases} for c in cases) or len(set(cases))!=len(cases):
            raise ValueError("choose at least one valid case")
        if mode not in ("run","compare","mutate") or (mode=="compare" and len(names)<2) or (mode!="compare" and len(names)!=1):
            raise ValueError("invalid adapter count for operation")
        label=self._label(data)
        limit=data.get("limit",500)
        if not self.lock.acquire(blocking=False):
            raise BusyError("worker is busy")
        try:
            kwargs={"select_cases":cases,"ocr":self.ocr,"ocr_language":self.ocr_language}
            if mode=="mutate":
                report=mutation_audit(self.manifest,self.adapters[names[0]],adapter_name=names[0],limit=limit,**kwargs)
            elif mode=="run":
                report=run_suite(self.manifest,self.adapters[names[0]],adapter_name=names[0],show_values=self.show_values,**kwargs)
            else:
                report=compare_runs(self.manifest,{n:self.adapters[n] for n in names},show_values=self.show_values,**kwargs)
            return self._persist(report,label)
        finally:
            self.lock.release()

    def regression(self,data):
        if not isinstance(data,dict):
            raise ValueError("invalid regression request")
        base,candidate=data.get("baseline"),data.get("candidate")
        if base==candidate:
            raise ValueError("choose two distinct history runs")
        budget=data.get("max_p95_ms")
        if budget is not None and (isinstance(budget,bool) or not isinstance(budget,(int,float))):
            raise ValueError("invalid p95 budget")
        clean=data.get("require_clean",False)
        if type(clean) is not bool:
            raise ValueError("invalid clean gate")
        if not self.lock.acquire(blocking=False):
            raise BusyError("worker is busy")
        try:
            r=regress(self.get_report(base),self.get_report(candidate),require_clean=clean,max_p95_ms=budget)
            return self._persist(r,self._label(data))
        finally:
            self.lock.release()

    def pdf(self, case_id, document_id):
        for case in self.suite.cases:
            if case.id==case_id:
                for document in case.documents:
                    if document.id==document_id:
                        path=resolve_document(self.manifest.parent,document.path)
                        if path.stat().st_size>MAX_PDF_BYTES:
                            raise ValueError("PDF exceeds size limit")
                        return path
        raise FileNotFoundError("document not found")

    def export(self, run_id, fmt):
        directory=self._entry(run_id)
        names={"json":["report.json"],"html":["report.html"],"csv":["failures.csv","analysis.csv"],"xml":["junit.xml"]}
        for name in names.get(fmt,[]):
            path=directory/name
            if not path.is_symlink() and path.is_file() and path.stat().st_size<=MAX_REPORT:
                return path
        raise FileNotFoundError("export not found")


class BusyError(ValueError): pass


class Server(ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=True
    def __init__(self, port, workbench):
        self.workbench=workbench
        super().__init__(("127.0.0.1",port),Handler)

class Handler(BaseHTTPRequestHandler):
    server_version="DocTestKit"
    sys_version=""
    def setup(self):
        super().setup()
        self.connection.settimeout(180)

    def log_message(self, *_):
        # Avoid logging filenames/content or query strings from local fixtures.
        pass

    def _hosts(self):
        port=self.server.server_address[1]
        return {f"127.0.0.1:{port}",f"localhost:{port}"}

    def _response(self,status,data,mime,filename=None):
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        if filename:
            self.send_header("Content-Disposition",f'attachment; filename="{filename}"')
        self.end_headers()
        try:self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError):pass

    def _json(self,status,obj):
        self._response(status,json.dumps(obj,ensure_ascii=False,allow_nan=False).encode(),"application/json; charset=utf-8")

    def _guard(self,post=False):
        if self.headers.get("Host") not in self._hosts():
            self._json(403,{"error":"Unrecognized loopback host."});return False
        if post:
            origin=self.headers.get("Origin")
            if origin and origin not in {"http://"+h for h in self._hosts()}:
                self._json(403,{"error":"Cross-origin request rejected."});return False
            provided=self.headers.get("X-DTK-Token","")
            if not provided.isascii() or not secrets.compare_digest(provided,self.server.workbench.token):
                self._json(403,{"error":"Session token invalid; refresh the page."});return False
            if self.headers.get_content_type()!="application/json":
                self._json(415,{"error":"Expected JSON."});return False
        return True

    def do_GET(self):
        if not self._guard():return
        p=urlsplit(self.path).path
        workbench=self.server.workbench
        try:
            assets={"/":("index.html","text/html; charset=utf-8"),"/app.js":("app.js","application/javascript; charset=utf-8"),
                    "/style.css":("style.css","text/css; charset=utf-8")}
            if p in assets:
                name,mime=assets[p]
                self._response(200,(files("doctestkit")/"web"/name).read_bytes(),mime)
                return
            if p=="/api/state":
                self._json(200,workbench.state());return
            parts=p.strip("/").split("/")
            if len(parts)==3 and parts[:2]==["api","history"]:
                self._json(200,workbench.get_report(parts[2]));return
            if len(parts)==4 and parts[:2]==["api","pdf"]:
                pdf=workbench.pdf(parts[2],parts[3])
                self._response(200,pdf.read_bytes(),"application/pdf");return
            if len(parts)==4 and parts[:2]==["api","export"]:
                path=workbench.export(parts[2],parts[3])
                mime={"html":"text/html; charset=utf-8","json":"application/json; charset=utf-8",
                      "csv":"text/csv; charset=utf-8","xml":"application/xml; charset=utf-8"}[parts[3]]
                self._response(200,path.read_bytes(),mime,path.name if parts[3]!="html" else None);return
            self._json(404,{"error":"Not found."})
        except FileNotFoundError:self._json(404,{"error":"Not found."})
        except Exception:self._json(400,{"error":"Could not read requested local data."})

    def do_POST(self):
        if not self._guard(post=True):return
        try:
            n=int(self.headers.get("Content-Length","-1"))
            if not 0<n<=MAX_BODY:
                self._json(413,{"error":"Invalid or oversized request."});return
            data=json.loads(self.rfile.read(n))
            workbench=self.server.workbench
            if self.path=="/api/run":result=workbench.execute(data)
            elif self.path=="/api/regress":result=workbench.regression(data)
            else:self._json(404,{"error":"Not found."});return
            self._json(200,result)
        except BusyError:self._json(409,{"error":"A run is already in progress."})
        except FileNotFoundError:self._json(404,{"error":"Saved run not found."})
        except ValueError as exc:
            # Pydantic validation errors can embed actual document values.
            from pydantic import ValidationError
            message="Invalid request or suite data." if isinstance(exc,(ValidationError,json.JSONDecodeError)) else str(exc)[:300]
            self._json(400,{"error":message})
        except Exception:self._json(500,{"error":"Execution failed. Check your local configuration."})

def serve(args):
    workspace=Path(args.workspace).resolve()
    manifest=Path(args.manifest).resolve() if args.manifest else workspace/"demo-suite"/"suite.json"
    if not args.manifest and not manifest.exists():
        generate_suite(manifest.parent,profile="advanced",include_scan=args.ocr)
    names=list(dict.fromkeys(["baseline","demo-bad",*(args.adapter or [])]))
    adapters={n:get_adapter(n,allow_remote=args.allow_remote) for n in names}
    workbench=Workbench(manifest,workspace,adapters=adapters,ocr=args.ocr,ocr_language=args.ocr_language,show_values=args.show_values)
    if not 0<=args.port<=65535:raise ValueError("invalid port")
    server=Server(args.port,workbench)
    url=f"http://127.0.0.1:{server.server_address[1]}"
    print(f"DocTestKit Workbench: {url}\nPress Ctrl+C to stop. Run history: {workbench.history}",flush=True)
    if args.open:webbrowser.open(url)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
    return 0
