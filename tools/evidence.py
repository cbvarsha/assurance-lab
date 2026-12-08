"""Run browser checks against the synthetic workbench and produce an evidence bundle."""
import argparse
from datetime import datetime, timezone
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import os
from threading import Thread
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"


def click(page, name):
    page.get_by_role("button", name=name, exact=True).click()


def status(page, message):
    expect(page.locator(".status")).to_have_text(message, timeout=3000)


def iq(page, url):
    response = page.goto(url)
    assert response and response.ok
    expect(page.get_by_role("navigation").get_by_role("link")).to_have_count(6)
    assert page.evaluate("window.isSecureContext && Boolean(crypto.subtle)")
    return "HTTP 200, six project links and required Web Crypto API available"


def csv_review(page, url):
    page.goto(url + "#csv")
    click(page, "Generate draft")
    status(page, "Draft awaiting human review")
    expect(page.locator("tbody tr")).to_have_count(3)
    click(page, "Approve draft")
    status(page, "Enter a review note before recording a decision.")
    page.get_by_label("Review note").fill("Checked six linked scripts against the three acceptance criteria.")
    click(page, "Approve draft")
    status(page, "Approved by demo reviewer")
    page.reload()
    status(page, "Approved by demo reviewer")
    click(page, "Verify audit history")
    status(page, "Audit chain verified")
    return "Three requirements traced, approval gated, persisted and audit chain verified"


def signing(page, url):
    page.goto(url + "#pki")
    click(page, "Sign artifact")
    status(page, "Artifact signed with a session-only key")
    click(page, "Verify artifact")
    status(page, "Signature valid")
    page.get_by_label("Artifact contents").fill("Edited release manifest")
    click(page, "Verify artifact")
    status(page, "Signature invalid for the current contents")
    return "Original manifest verified and edited manifest rejected"


def audit(page, url):
    page.goto(url + "#audit")
    click(page, "Review events")
    status(page, "3 findings across 5 events")
    page.get_by_text("Three failed logins within five minutes", exact=False).click()
    expect(page.get_by_text('"id": "E-03"', exact=False)).to_be_visible()
    return "Three signals surfaced across five synthetic events with source IDs"


def evaluation(page, url):
    page.goto(url + "#eval")
    click(page, "Run evaluation")
    status(page, "2/3 passed · 1 regression(s)")
    expect(page.get_by_role("cell", name="Incorrect", exact=True)).to_be_visible()
    return "Two passing cases and one known regression surfaced"


def model(page, url):
    page.goto(url + "#model")
    click(page, "Generate validation pack")
    status(page, "Acceptance threshold missed · Drift alert")
    with page.expect_download() as downloaded:
        click(page, "Download validation pack")
    record = json.loads(downloaded.value.path().read_text())
    assert record["monitoring"]["drop"] == 0.07
    assert record["changeControl"]["disposition"].startswith("Pending")
    return "Acceptance failure, seven-point drift and revalidation recorded"


CHECKS = [
    ("IQ", "install", "Installation prerequisites", iq),
    ("OQ", "approval", "Draft review and audit integrity", csv_review),
    ("OQ", "signing", "Artifact verification and change detection", signing),
    ("PQ", "audit", "Audit reviewer scenario", audit),
    ("PQ", "evaluation", "Evaluator regression scenario", evaluation),
    ("PQ", "model", "Model validation handover", model),
]


def report(output, manifest):
    pdf = canvas.Canvas(str(output / "executed-report.pdf"), pagesize=A4)
    pdf.setTitle("Assurance Lab | Executed qualification-style report")
    width, height = A4
    for run in manifest["runs"]:
        pdf.setFillColor(colors.HexColor("#142122"))
        pdf.rect(0, height - 108, width, 108, fill=True, stroke=False)
        pdf.setFillColor(colors.white)
        pdf.setFont("Helvetica-Bold", 18)
        pdf.drawString(40, height - 51, f'{run["stage"]} | {run["title"]}')
        pdf.setFont("Helvetica", 10)
        pdf.drawString(40, height - 77, "Executed browser evidence / Synthetic qualification-style example")
        pdf.setFillColor(colors.black)
        pdf.setFont("Helvetica", 10)
        details = [
            ("Run", manifest["run_id"]), ("Execution agent", manifest["executor"]),
            ("Browser", manifest["browser"]), ("Captured UTC", run["at"]),
            ("Result", "PASS" if run["passed"] else "FAIL"),
            ("Observed", run["observed"]), ("Screenshot SHA-256", run["sha256"]),
        ]
        for index, (label, value) in enumerate(details):
            pdf.drawString(40, height - 139 - index * 24, label)
            pdf.drawString(145, height - 139 - index * 24, value[:90])
        pdf.drawImage(ImageReader(output / run["screenshot"]), 40, 140, width - 80, 330, preserveAspectRatio=True, anchor="n")
        pdf.drawString(40, 45, "See manifest.json and browser log for full execution records.")
        pdf.showPage()
    pdf.save()


def run(output):
    output.mkdir(parents=True, exist_ok=True)
    manifest = {"run_id":str(uuid4()), "executor":"Playwright / Assurance Lab", "runs":[]}
    logs = []
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=SITE)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/"
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM_EXECUTABLE"))
            manifest["browser"] = browser.version
            try:
                for stage, name, title, check in CHECKS:
                    page = browser.new_page(viewport={"width":1280, "height":920})
                    page.on("console", lambda message: logs.append({"check":name, "type":message.type, "text":message.text}))
                    page.on("pageerror", lambda error: logs.append({"check":name, "type":"pageerror", "text":str(error)}))
                    try:
                        observed = check(page, url)
                        passed = True
                    except Exception as error:
                        observed = str(error).strip().splitlines()[0] or type(error).__name__
                        passed = False
                    logs.append({"check":name, "type":"check_result", "at":datetime.now(timezone.utc).isoformat(),
                                 "passed":passed, "observed":observed})
                    screenshot = output / f"{name}.png"
                    page.screenshot(path=screenshot, full_page=True)
                    captured = datetime.now(timezone.utc).isoformat()
                    manifest["runs"].append({"stage":stage,"title":title,"at":captured,"passed":passed,"observed":observed,
                                             "screenshot":screenshot.name,"sha256":sha256(screenshot.read_bytes()).hexdigest()})
                    page.close()
            finally:
                browser.close()
                server.shutdown()
    (output / "browser-log.json").write_text(json.dumps(logs, indent=2))
    manifest["browser_log_sha256"] = sha256((output / "browser-log.json").read_bytes()).hexdigest()
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2))
    report(output, manifest)
    for check in manifest["runs"]:
        print(f'{check["stage"]} {"PASS" if check["passed"] else "FAIL"} {check["observed"]}')
    return 0 if all(check["passed"] for check in manifest["runs"]) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=SITE / "evidence")
    raise SystemExit(run(parser.parse_args().out))
