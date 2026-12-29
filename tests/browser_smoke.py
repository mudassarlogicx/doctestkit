"""Opt-in browser flow test: python -m playwright install chromium; python tests/browser_smoke.py."""
from pathlib import Path
import tempfile
import threading
from playwright.sync_api import sync_playwright, expect
from doctestkit import generate_suite
from doctestkit.workbench import Workbench, Server

def main():
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory)
        manifest=generate_suite(root/"suite",profile="advanced")
        wb=Workbench(manifest,root/"workspace")
        server=Server(0,wb)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch()
                page=browser.new_page(viewport={"width":1366,"height":900})
                errors=[]
                page.on("pageerror",lambda error:errors.append(str(error)))
                page.goto(f"http://127.0.0.1:{server.server_address[1]}")
                expect(page.locator("h1")).to_have_text("Run suite")
                page.get_by_role("button",name="Run evaluation").click()
                expect(page.locator("h1")).to_have_text("Evaluation result")
                expect(page.get_by_text("15/15",exact=True).first).to_be_visible()
                page.locator('.sidebar [data-nav="run"]').click()
                page.locator('[data-adapter="demo-bad"]').check()
                page.get_by_role("button",name="Run evaluation").click()
                expect(page.locator("h1")).to_have_text("Evaluation result")
                expect(page.get_by_text("0/15",exact=True).first).to_be_visible()
                page.locator('.sidebar [data-nav="run"]').click()
                page.get_by_role("button",name="Compare",exact=True).click()
                page.get_by_role("button",name="Compare adapters",exact=True).click()
                expect(page.locator("h1")).to_have_text("Adapter comparison")
                page.locator('.sidebar [data-nav="run"]').click()
                page.get_by_role("button",name="Mutation audit",exact=True).click()
                page.locator('[data-adapter="baseline"]').check()
                page.get_by_role("button",name="Run mutation audit",exact=True).click()
                expect(page.locator("h1")).to_have_text("Mutation audit")
                expect(page.get_by_text("100%",exact=True).first).to_be_visible()
                page.locator('.sidebar [data-nav="cases"]').click()
                page.locator("#case-search").fill("same_value_context")
                expect(page.locator("#case-matches")).to_have_text("1 case")
                expect(page.locator(".case-card")).to_have_count(1)
                runs=[r for r in wb.list_history() if r["kind"]=="run"]
                good=next(r for r in runs if r["passed"])
                bad=next(r for r in runs if not r["passed"])
                page.locator('.sidebar [data-nav="regression"]').click()
                page.locator("#baseline").select_option(good["id"])
                page.locator("#candidate").select_option(bad["id"])
                page.get_by_role("button",name="Analyze regression").click()
                expect(page.locator("h1")).to_have_text("Regression result")
                expect(page.get_by_text("No new failures")).to_be_visible()
                page.set_viewport_size({"width":390,"height":844})
                page.locator('.sidebar [data-nav="run"]').click()
                expect(page.locator("h1")).to_have_text("Run suite")
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"),"mobile viewport overflow"
                assert not errors,errors
                browser.close()
                print("Browser smoke passed: run, compare, mutation, case search, saved regression, mobile viewport")
        finally:
            server.shutdown();server.server_close();thread.join(timeout=5)
if __name__=="__main__":main()
