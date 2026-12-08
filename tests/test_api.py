from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import sqlite3

from fastapi.testclient import TestClient
import httpx
import pytest

from api import generation
from api.fixtures import SAMPLES
from api.main import create_app
from api.store import session, verify

PASSWORDS = {role:"fixture-password-" + role for role in ("author","reviewer","admin")}

@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.delenv("CSV_LLM_URL",raising=False)
    path=tmp_path/"app.sqlite"
    with TestClient(create_app(path,PASSWORDS)) as client:
        yield client,path

def login(client,name):
    response=client.post("/login",json={"username":name,"password":PASSWORDS[name]})
    assert response.status_code==200
    return {"Authorization":"Bearer "+response.json()["token"]}

def draft(client,author):
    uri=client.post("/urs",headers=author,json=SAMPLES["reporting"])
    assert uri.status_code==201
    result=client.post("/drafts/generate",headers=author,json={"urs_id":uri.json()["id"]})
    assert result.status_code==201
    return client.get(f'/drafts/{result.json()["id"]}',headers=author).json()

def test_csv_urs_001_only_qa_reviewer_and_exact_digest(app):
    client,_=app
    author,reviewer,admin=[login(client,name) for name in PASSWORDS]
    item=draft(client,author)
    url=f'/drafts/{item["id"]}/approve'
    payload={"note":"Reviewed revision","digest":item["digest"]}
    assert client.post(url,json=payload).status_code==401
    for headers in [author,admin]:
        assert client.post(url,json=payload,headers=headers).status_code==403
    assert client.post(url,json={**payload,"digest":"0"*64},headers=reviewer).status_code==409
    assert client.get(url.replace("/approve","/protocol.pdf"),headers=author).status_code==409
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:client.post(url,json=payload,headers=reviewer).status_code,range(2)))
    assert sorted(results)==[200,409]
    pdf=client.get(url.replace("/approve","/protocol.pdf"),headers=author)
    assert pdf.status_code==200 and pdf.content.startswith(b"%PDF-")

def test_csv_urs_002_audit_chain_and_database_append_only(app):
    client,path=app
    author,reviewer=[login(client,n) for n in ("author","reviewer")]
    item=draft(client,author)
    response=client.post(f'/drafts/{item["id"]}/approve',headers=reviewer,
                         json={"note":"Reviewer confirmed coverage","digest":item["digest"]})
    assert response.status_code==200
    history=client.get("/audit",headers=reviewer).json()["events"]
    event=next(e for e in history if e["action"]=="draft_approved")
    assert event["actor"]=="reviewer"
    assert event["details"]["digest"]==item["digest"]
    assert event["details"]["draft_id"]==item["id"]
    assert datetime.fromisoformat(event["details"]["at"]).utcoffset().total_seconds()==0
    assert client.get("/audit/verify",headers=reviewer).json()["valid"]
    with pytest.raises(sqlite3.IntegrityError,match="append-only"):
        with session(path,write=True) as db:
            db.execute("UPDATE audit_events SET actor='tampered' WHERE sequence=1")
    with session(path,write=True) as db:
        db.execute("DROP TRIGGER audit_no_update")
        db.execute("UPDATE audit_events SET actor='tampered' WHERE sequence=1")
        assert verify(db)["failed_sequence"]==1

def test_csv_urs_003_inclusive_utc_filter(app):
    client,_=app
    author,reviewer=[login(client,n) for n in ("author","reviewer")]
    draft(client,author)
    baseline=client.get("/audit",headers=reviewer).json()["events"]
    moment=baseline[-1]["at"]
    filtered=client.get("/audit",params={"start":moment,"end":moment},headers=reviewer).json()
    assert [row["sequence"] for row in filtered["events"]]==[baseline[-1]["sequence"]]
    assert client.get("/audit",params={"start":"2026-01-01T10:00:00"},headers=reviewer).status_code==422
    assert client.get("/audit",headers=author).status_code==403

def test_duplicate_urs_rejected_and_saved_draft_keeps_provenance(app):
    client,_=app
    author=login(client,"author")
    req=SAMPLES["reporting"]["requirements"][0]
    assert client.post("/urs",headers=author,json={"title":"Duplicate","requirements":[req,req]}).status_code==422
    item=draft(client,author)
    assert item["mode"]=="rule-based"
    assert item["prompt_version"]==generation.PROMPT_VERSION
    assert item["coverage"]=={"orphan_tests":[],"missing_tests":[]}
    assert len(item["scripts"])==6
    assert client.post("/logout",headers=author).status_code==204
    assert client.get("/drafts",headers=author).status_code==401

def test_model_response_validated_and_malformed_rejected(monkeypatch):
    monkeypatch.setenv("CSV_LLM_URL","http://model.test")
    monkeypatch.setenv("CSV_LLM_MODEL","fixture")
    reqs=SAMPLES["reporting"]["requirements"]
    valid=generation.rules(reqs)
    captured=[]
    def respond(url,**kwargs):
        captured.append((url,kwargs))
        return httpx.Response(200,request=httpx.Request("POST",url),json={
            "model":"fixture-tag","message":{"content":json.dumps({"rows":valid})}})
    monkeypatch.setattr(generation.httpx,"post",respond)
    _,mode,meta=generation.generate(reqs)
    assert mode=="model-assisted" and meta["response_model"]=="fixture-tag"
    assert captured[0][0].endswith("/api/chat") and "format" in captured[0][1]["json"]
    valid[0]["ref"]="URS-UNEXPECTED"
    _,mode,meta=generation.generate(reqs)
    assert mode=="rule-based" and meta["fallback_reason"]
    valid[0]["priority"]="invalid"
    assert generation.generate(reqs)[1]=="rule-based"
