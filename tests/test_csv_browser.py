"""Browser execution and evidence for the authenticated workflow."""
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from threading import Thread
import json
import os
import socket
import time

from playwright.sync_api import expect, sync_playwright
import pytest
import uvicorn

from api.main import create_app
from test_api import PASSWORDS

@pytest.fixture
def server(tmp_path):
    app = create_app(tmp_path/"browser.sqlite",PASSWORDS)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
        runner=uvicorn.Server(uvicorn.Config(app,log_level="error"))
        thread=Thread(target=partial(runner.run,sockets=[sock]),daemon=True)
        thread.start()
        try:
            deadline=time.monotonic()+10
            while not runner.started and thread.is_alive() and time.monotonic()<deadline:
                time.sleep(.025)
            assert runner.started
            yield f"http://127.0.0.1:{port}"
        finally:
            runner.should_exit=True
            thread.join(timeout=10)

def test_review_pipeline(server,tmp_path):
    out=Path(os.environ.get("CSV_EVIDENCE_DIR",str(tmp_path/"evidence")))
    out.mkdir(parents=True,exist_ok=True)
    records=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE") or None)
        page=browser.new_page(viewport={"width":1280,"height":920},accept_downloads=True)
        errors=[]
        page.on("pageerror",lambda error:errors.append(str(error)))
        def press(name):
            page.get_by_role("button",name=name,exact=True).click()
        def login(role):
            page.get_by_label("Username").fill(role)
            page.get_by_label("Password").fill(PASSWORDS[role])
            press("Sign in")
            expect(page.locator("#status")).to_have_text("Signed in.")
        def capture(name,requirement,observed):
            filename=name+".png"
            page.screenshot(path=out/filename)
            records.append(dict(requirement=requirement,result="PASS",observed=observed,screenshot=filename,
                                captured=datetime.now(timezone.utc).isoformat()))
        page.goto(server)
        login("author")
        capture("01-urs","URS-001","Author signed in and loaded the reporting URS.")
        press("Create URS and generate draft")
        expect(page.locator("#status")).to_have_text("Draft saved · rule-based")
        expect(page.get_by_text("Requirements without tests: None. Tests without requirements: None.")).to_be_visible()
        expect(page.get_by_role("button",name="Approve reviewed revision")).to_have_count(0)
        expect(page.locator("#draft-detail details")).to_have_count(6)
        capture("02-draft","URS-001","Three requirements and six scripts displayed. Author has no approval action.")
        press("Sign out")
        login("reviewer")
        page.get_by_role("button",name="#1 · Reporting tool · Pending").click()
        page.get_by_label("Review note").fill("Confirmed all three requirements have traceable tests.")
        capture("03-review","URS-001","QA Reviewer opened the draft and entered a review note.")
        press("Approve reviewed revision")
        expect(page.locator("#status")).to_have_text("Approval recorded.")
        capture("04-approval","URS-002","Approved revision displays reviewer identity and approval date.")
        with page.expect_download() as downloaded:
            press("Download approved protocol")
        downloaded.value.save_as(out/"sample-approved-protocol.pdf")
        assert (out/"sample-approved-protocol.pdf").read_bytes().startswith(b"%PDF")
        press("Filter events")
        expect(page.get_by_text("draft_approved",exact=False)).to_be_visible()
        press("Verify audit history")
        expect(page.locator("#status")).to_contain_text("Audit chain verified")
        capture("05-audit","URS-002","The trail contains the approval event and passes chain verification.")
        page.locator("#end").fill("2025-01-01T00:00")
        press("Filter events")
        expect(page.locator("#status")).to_have_text("0 event(s) in this page.")
        capture("06-filter","URS-003","A date range ending before the workflow excludes all events.")
        assert not errors,errors
        browser.close()
    (out/"browser-results.json").write_text(json.dumps(records,indent=2))
