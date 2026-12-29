import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError

from doctestkit import generate_suite
from doctestkit.workbench import Workbench,Server

class WorkbenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.tmp.name)
        cls.manifest=generate_suite(cls.root/"suite",profile="advanced")
        cls.workbench=Workbench(cls.manifest,cls.root/"workspace")
        cls.server=Server(0,cls.workbench)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        cls.url=f"http://127.0.0.1:{cls.server.server_address[1]}"
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join(timeout=5);cls.tmp.cleanup()
    def request(self, route, data=None, *, token=True, headers=None):
        h=dict(headers or {})
        payload=None
        if data is not None:
            h["Content-Type"]="application/json"
            if token:h["X-DTK-Token"]=self.workbench.token
            payload=json.dumps(data).encode()
        try:
            with urlopen(Request(self.url+route,data=payload,headers=h),timeout=20) as res:
                return res.status,res.read(),res.headers
        except HTTPError as exc:
            return exc.code,exc.read(),exc.headers
    def json(self,*args,**kwargs):
        status,body,_=self.request(*args,**kwargs)
        return status,json.loads(body)
    def run_request(self,adapter="baseline"):
        status,response=self.json("/api/run",{"mode":"run","adapters":[adapter],"cases":["invoice"],"label":adapter})
        self.assertEqual(status,200)
        return response
    def test_asset_delivery_and_headers(self):
        for asset,fragment in [("/","DocTestKit Workbench"),("/style.css",".sidebar"),("/app.js","/api/run")]:
            status,body,headers=self.request(asset);self.assertEqual(status,200)
            self.assertIn(fragment.encode(),body)
            self.assertEqual(headers["Cache-Control"],"no-store")
            self.assertIn("frame-ancestors 'none'",headers["Content-Security-Policy"])
    def test_state_and_source(self):
        status,state=self.json("/api/state");self.assertEqual(status,200)
        self.assertEqual(len(state["cases"]),15)
        self.assertIn("baseline",[a["name"] for a in state["adapters"]])
        status,pdf,headers=self.request("/api/pdf/invoice/invoice")
        self.assertEqual(status,200);self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertEqual(headers["Content-Type"],"application/pdf")
    def test_run_history_and_export(self):
        r=self.run_request()
        self.assertTrue(r["report"]["passed"])
        status,saved=self.json("/api/history/"+r["id"])
        self.assertEqual(status,200);self.assertEqual(saved,r["report"])
        for fmt,fragment in [("json",b"schema_version"),("html",b"Extraction test report"),("csv",b"adapter,case,check"),("xml",b"testsuites")]:
            status,body,_=self.request("/api/export/"+r["id"]+"/"+fmt)
            self.assertEqual(status,200);self.assertIn(fragment,body)
        reopened=Workbench(self.manifest,self.root/"workspace")
        self.assertTrue(any(h["id"]==r["id"] for h in reopened.list_history()))
    def test_compare_mutate_and_regress(self):
        status,comp=self.json("/api/run",{"mode":"compare","adapters":["baseline","demo-bad"],"cases":["same_value_context"]})
        self.assertEqual(status,200);self.assertFalse(comp["report"]["passed"])
        self.assertEqual(len(comp["report"]["runs"]),2)
        status,mut=self.json("/api/run",{"mode":"mutate","adapters":["baseline"],"cases":["same_value_context"]})
        self.assertEqual(status,200);self.assertTrue(mut["report"]["passed"])
        self.assertGreater(mut["report"]["summary"]["mutations_detected"],10)
        good=self.run_request();bad=self.run_request("demo-bad")
        status,diff=self.json("/api/regress",{"baseline":good["id"],"candidate":bad["id"],"require_clean":True})
        self.assertEqual(status,200);self.assertFalse(diff["report"]["passed"])
        self.assertGreater(diff["report"]["summary"]["regressions"],0)
        code,_,_=self.request("/api/export/"+mut["id"]+"/csv");self.assertEqual(code,200)
    def test_security_rejects_cross_origin_and_missing_token(self):
        payload={"mode":"run","adapters":["baseline"],"cases":["invoice"]}
        self.assertEqual(self.json("/api/run",payload,token=False)[0],403)
        self.assertEqual(self.json("/api/run",payload,headers={"Origin":"https://evil.example"})[0],403)
        self.assertEqual(self.request("/api/state",headers={"Host":"evil.example"})[0],403)
    def test_invalid_adapter_and_case_and_path(self):
        self.assertEqual(self.json("/api/run",{"mode":"run","adapters":["python:arbitrary:code"],"cases":["invoice"]})[0],400)
        self.assertEqual(self.json("/api/run",{"mode":"run","adapters":["baseline"],"cases":[]})[0],400)
        self.assertEqual(self.request("/api/pdf/unknown/unknown")[0],404)
        self.assertIn(self.request("/api/history/..")[0],(400,404))
    def test_busy_lock(self):
        self.workbench.lock.acquire()
        try:
            status,_=self.json("/api/run",{"mode":"run","adapters":["baseline"],"cases":["invoice"]})
            self.assertEqual(status,409)
        finally:self.workbench.lock.release()
