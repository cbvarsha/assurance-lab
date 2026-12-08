"""Authenticated validation workflow."""
from contextlib import asynccontextmanager
from datetime import timezone
from functools import partial
from hashlib import scrypt, sha256
from hmac import compare_digest
from io import BytesIO
from pathlib import Path
from secrets import token_hex, token_urlsafe
from time import time
from typing import Annotated
from xml.sax.saxutils import escape
import json
import os

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.staticfiles import StaticFiles
from pydantic import AwareDatetime, Field
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from . import fixtures, generation
from .store import append, canonical, digest, initialize, now, session, verify

ROOT = Path(__file__).resolve().parents[1]
ROLES = {"author":"Author", "reviewer":"QA Reviewer", "admin":"Admin"}

class Login(generation.StrictModel):
    username: generation.Short
    password: generation.Short

class Generate(generation.StrictModel):
    urs_id: int

class Approval(generation.StrictModel):
    digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    note: generation.Short

def password_hash(password, salt):
    return scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()

def seed_users(db, passwords):
    for username, role in ROLES.items():
        updated = passwords.get(username)
        if not updated:
            continue
        row = db.execute("SELECT id,password FROM users WHERE username=?", (username,)).fetchone()
        if row:
            salt, old = row["password"].split(":")
            if compare_digest(password_hash(updated,salt), old):
                continue
        salt = token_hex(16)
        stored = salt + ":" + password_hash(updated,salt)
        if row:
            db.execute("UPDATE users SET password=? WHERE id=?", (stored,row["id"]))
            db.execute("DELETE FROM sessions WHERE user_id=?", (row["id"],))
        else:
            db.execute("INSERT INTO users(username,password,role) VALUES(?,?,?)", (username,stored,role))
        append(db, "system", "account_configured", {"username":username,"role":role})

def utc(value):
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")

def create_app(path=None, passwords=None):
    path = path or os.getenv("CSV_DB_PATH", "data/assurance.sqlite3")
    transaction = partial(session,path)

    @asynccontextmanager
    async def lifespan(_app):
        initialize(path)
        settings = passwords if passwords is not None else {
            role:os.getenv("CSV_" + role.upper() + "_PASSWORD") for role in ROLES}
        with transaction(write=True) as db:
            seed_users(db,settings)
        yield

    app = FastAPI(title="Assurance Lab — Validation API", version="1.0", lifespan=lifespan)

    def identity(authorization: str = Header(default="")):
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token or len(token)>256:
            raise HTTPException(401,"Sign in to continue")
        with transaction() as db:
            user = db.execute("""SELECT u.id,u.username,u.role FROM sessions s JOIN users u ON u.id=s.user_id
                                 WHERE s.token_hash=? AND s.expires>?""",
                              (sha256(token.encode()).hexdigest(),int(time()))).fetchone()
        if user is None:
            raise HTTPException(401,"Session expired or invalid")
        return dict(user)

    def role(*allowed):
        def check(user=Depends(identity)):
            if user["role"] not in allowed:
                raise HTTPException(403,"This action requires an authorized role")
            return user
        return check

    authors = role("Author")
    reviewer = role("QA Reviewer")
    audit_reader = role("QA Reviewer","Admin")

    @app.get("/health")
    def health():
        with transaction() as db:
            db.execute("SELECT id FROM users LIMIT 1").fetchone()
        return {"status":"ok"}

    @app.post("/login")
    def login(payload: Login, response: Response):
        with transaction() as db:
            found = db.execute("SELECT * FROM users WHERE username=?", (payload.username,)).fetchone()
        salt, expected = found["password"].split(":") if found else ("0"*32,"0"*128)
        if not compare_digest(password_hash(payload.password,salt),expected) or not found:
            raise HTTPException(401,"Invalid credentials")
        token = token_urlsafe(32)
        with transaction(write=True) as db:
            current = db.execute("SELECT password FROM users WHERE id=?", (found["id"],)).fetchone()
            if current is None or current["password"] != found["password"]:
                raise HTTPException(401,"Invalid credentials")
            db.execute("DELETE FROM sessions WHERE expires<=?", (int(time()),))
            db.execute("INSERT INTO sessions VALUES(?,?,?)",
                       (sha256(token.encode()).hexdigest(),found["id"],int(time())+3600))
            append(db,found["username"],"signed_in",{})
        response.headers["Cache-Control"] = "no-store"
        return dict(token=token, username=found["username"], role=found["role"])

    @app.post("/logout", status_code=204)
    def logout(authorization: str = Header(default=""), user=Depends(identity)):
        with transaction(write=True) as db:
            db.execute("DELETE FROM sessions WHERE token_hash=?",
                       (sha256(authorization.partition(" ")[2].encode()).hexdigest(),))
            append(db,user["username"],"signed_out",{})

    @app.get("/samples")
    def samples(_user=Depends(identity)):
        return fixtures.SAMPLES

    @app.post("/urs", status_code=201)
    def create_urs(payload:generation.URS, user=Depends(authors)):
        reqs = payload.model_dump()["requirements"]
        if len({r["ref"] for r in reqs}) != len(reqs):
            raise HTTPException(422,"Requirement IDs must be unique within the URS")
        with transaction(write=True) as db:
            uid = db.execute("INSERT INTO urs(title,author,created) VALUES(?,?,?)",
                             (payload.title,user["id"],now())).lastrowid
            db.executemany("INSERT INTO requirements VALUES(?,?,?,?)",
                           [(uid,r["ref"],r["title"],r["acceptance"]) for r in reqs])
            append(db,user["username"],"urs_created",{"urs_id":uid,"requirements":len(reqs)})
        return {"id":uid}

    @app.get("/urs")
    def list_urs(user=Depends(authors)):
        with transaction() as db:
            return [dict(r) for r in db.execute("SELECT id,title,created FROM urs WHERE author=? ORDER BY id DESC",(user["id"],))]

    @app.post("/drafts/generate", status_code=201)
    def create_draft(payload:Generate, user=Depends(authors)):
        with transaction() as db:
            urs = db.execute("SELECT * FROM urs WHERE id=? AND author=?",(payload.urs_id,user["id"])).fetchone()
            if urs is None:
                raise HTTPException(404,"URS not found")
            reqs = read_requirements(db,payload.urs_id)
        rows, mode, provenance = generation.generate(reqs)
        model = provenance.get("response_model")
        risk = [{k:row[k] for k in ("ref","priority","rationale")} for row in rows]
        tests = [dict(ref=row["ref"], test_id=f"{row['ref']}-T{i}", scenario=case,
                      instructions=row[case]["steps"],expected=row[case]["expected"])
                 for row in rows for i,case in enumerate(("nominal","negative"),1)]
        metadata = dict(urs_id=payload.urs_id, author=user["id"], created=now(), mode=mode,
                        model=model,prompt_version=generation.PROMPT_VERSION,provenance=canonical(provenance))
        checksum = draft_digest(metadata,reqs,risk,tests)
        with transaction(write=True) as db:
            draft_id = db.execute("""INSERT INTO drafts(urs_id,author,created,mode,model,prompt_version,provenance,digest)
                      VALUES(:urs_id,:author,:created,:mode,:model,:prompt_version,:provenance,:digest)""",
                                  {**metadata,"digest":checksum}).lastrowid
            db.executemany("INSERT INTO risks VALUES(?,?,?,?)",
                           [(draft_id,r["ref"],r["priority"],r["rationale"]) for r in risk])
            db.executemany("INSERT INTO scripts VALUES(?,?,?,?,?,?)",
                           [(draft_id,t["ref"],t["test_id"],t["scenario"],canonical(t["instructions"]),t["expected"]) for t in tests])
            append(db,user["username"],"draft_generated",{"draft_id":draft_id,"mode":mode,"digest":checksum})
        return {"id":draft_id,"mode":mode}

    @app.get("/drafts")
    def list_drafts(user=Depends(identity)):
        limit = "" if user["role"] != "Author" else "WHERE d.author=?"
        args = () if not limit else (user["id"],)
        with transaction() as db:
            return [dict(r) for r in db.execute("""SELECT d.id,d.created,d.mode,u.title,
                    (a.draft_id IS NOT NULL) AS approved
                    FROM drafts d JOIN urs u ON u.id=d.urs_id LEFT JOIN approvals a ON a.draft_id=d.id
                    """ + limit + " ORDER BY d.id DESC",args)]

    @app.get("/drafts/{draft_id}")
    def detail(draft_id:int,user=Depends(identity)):
        with transaction() as db:
            return read_draft(db,draft_id,user)

    @app.post("/drafts/{draft_id}/approve")
    def approve(draft_id:int,payload:Approval,user=Depends(reviewer)):
        with transaction(write=True) as db:
            draft = read_draft(db,draft_id,user)
            if draft["author_id"] == user["id"]:
                raise HTTPException(403,"Authors cannot approve their own drafts")
            if draft["approval"]:
                raise HTTPException(409,"This revision already has an approval")
            if payload.digest != draft["digest"]:
                raise HTTPException(409,"Digest mismatch. Reload and review the current revision.")
            coverage = draft["coverage"]
            if coverage["missing_tests"] or coverage["orphan_tests"]:
                raise HTTPException(409,"Resolve coverage gaps before approval")
            at = now()
            db.execute("INSERT INTO approvals VALUES(?,?,?,?,?)",(draft_id,user["id"],at,payload.note,payload.digest))
            append(db,user["username"],"draft_approved",{"draft_id":draft_id,"at":at,"digest":payload.digest,
                                                        "reviewer":user["username"],"meaning":"Protocol draft approved",
                                                        "note":payload.note})
        return {"reviewer":user["username"],"at":at,"digest":payload.digest}

    @app.get("/drafts/{draft_id}/protocol.pdf")
    def export(draft_id:int,user=Depends(identity)):
        with transaction() as db:
            draft = read_draft(db,draft_id,user)
            if not draft["approval"] or draft["approval"]["digest"] != draft["digest"]:
                raise HTTPException(409,"Approval of this exact revision is required")
        return Response(protocol_pdf(draft),media_type="application/pdf",
                        headers={"Content-Disposition":f'attachment; filename="protocol-{draft_id}.pdf"',
                                 "Cache-Control":"no-store"})

    @app.get("/audit")
    def audit(start:AwareDatetime|None=None,end:AwareDatetime|None=None,
              after:Annotated[int,Query(ge=0)]=0,user=Depends(audit_reader)):
        if start is not None and end is not None and start>end:
            raise HTTPException(422,"The start must precede the end")
        with transaction() as db:
            rows = db.execute("""SELECT * FROM audit_events WHERE sequence>? AND at>=? AND at<=?
                                 ORDER BY sequence LIMIT 501""",(after,utc(start) if start else "",
                                                               utc(end) if end else "9999")).fetchall()
            return {"events":[{**dict(row),"details":json.loads(row["details"])} for row in rows[:500]],
                    "next":rows[499]["sequence"] if len(rows)>500 else None}

    @app.get("/audit/verify")
    def verify_audit(user=Depends(audit_reader)):
        with transaction() as db:
            return verify(db)

    app.mount("/",StaticFiles(directory=ROOT/"web",html=True),name="web")
    return app

def read_requirements(db,urs_id):
    return [dict(r) for r in db.execute("SELECT ref,title,acceptance FROM requirements WHERE urs_id=? ORDER BY ref",(urs_id,))]

def draft_digest(metadata, requirements, risks, scripts):
    return digest(dict(metadata=metadata,requirements=requirements,
                       risks=sorted(risks,key=lambda row:row["ref"]),
                       scripts=sorted(scripts,key=lambda row:row["test_id"])))

def read_draft(db,draft_id,user):
    row = db.execute("""SELECT d.*,u.title,a.username AS author_name FROM drafts d JOIN urs u ON u.id=d.urs_id
                        JOIN users a ON a.id=d.author WHERE d.id=?""",(draft_id,)).fetchone()
    if row is None or (user["role"]=="Author" and row["author"]!=user["id"]):
        raise HTTPException(404,"Draft not found")
    reqs = read_requirements(db,row["urs_id"])
    risk = [dict(r) for r in db.execute("SELECT ref,priority,rationale FROM risks WHERE draft_id=? ORDER BY ref",(draft_id,))]
    scripts = [{**dict(t),"instructions":json.loads(t["instructions"])} for t in db.execute(
        "SELECT ref,test_id,scenario,instructions,expected FROM scripts WHERE draft_id=? ORDER BY test_id",(draft_id,))]
    metadata = {k:row[k] for k in ("urs_id","author","created","mode","model","prompt_version","provenance")}
    if draft_digest(metadata,reqs,risk,scripts)!=row["digest"]:
        raise HTTPException(409,"The stored draft failed its integrity check")
    approval = db.execute("""SELECT a.at,a.note,a.digest,u.username AS reviewer FROM approvals a
                             JOIN users u ON a.reviewer=u.id WHERE a.draft_id=?""",(draft_id,)).fetchone()
    ids = {r["ref"] for r in reqs}
    linked = {t["ref"] for t in scripts}
    return dict(id=draft_id,title=row["title"],author_id=row["author"],author=row["author_name"],
                created=row["created"],mode=row["mode"],model=row["model"],prompt_version=row["prompt_version"],
                provenance=json.loads(row["provenance"]),digest=row["digest"],requirements=reqs,risks=risk,
                scripts=scripts,approval=dict(approval) if approval else None,
                coverage=dict(missing_tests=sorted(ids-linked),
                              orphan_tests=[t["test_id"] for t in scripts if t["ref"] not in ids]))

def protocol_pdf(draft):
    styles = getSampleStyleSheet()
    story = []
    def add(text,kind="BodyText"):
        story.append(Paragraph(escape(str(text)),styles[kind]))
        story.append(Spacer(1,6))
    approval = draft["approval"]
    add("Approved validation protocol","Title")
    add(f'{draft["title"]} | Draft {draft["id"]} | {draft["mode"]}',"Heading2")
    add(f'Author: {draft["author"]} · Drafted: {draft["created"]}')
    add(f'Reviewer: {approval["reviewer"]} · Approved: {approval["at"]} · Meaning: Protocol draft approved')
    add(approval["note"])
    add(f'Reviewed SHA-256: {draft["digest"]}')
    add("Traceability matrix","Heading2")
    for req in draft["requirements"]:
        ids = ", ".join(t["test_id"] for t in draft["scripts"] if t["ref"]==req["ref"])
        add(f'{req["ref"]} | {req["title"]} | {ids}')
    add("Risk assessment","Heading2")
    for risk in draft["risks"]:
        add(f'{risk["ref"]} | {risk["priority"]} | {risk["rationale"]}')
    add("Test scripts","Heading2")
    for test in draft["scripts"]:
        add(f'{test["test_id"]} · {test["scenario"]}',"Heading3")
        for i,step in enumerate(test["instructions"],1):
            add(f"{i}. {step}")
        add('Expected: '+test["expected"])
    add("This document records a protocol approval. Execution results are recorded separately.")
    out = BytesIO()
    SimpleDocTemplate(out,title=f'Assurance Lab Protocol {draft["id"]}').build(story)
    return out.getvalue()

app = create_app()
