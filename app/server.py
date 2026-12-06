import json
import os
import re
from pathlib import Path
import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from app.d1 import first, rows, run

DEFAULT_ISSUER = "https://atdev-accounts.cristopheriguaran-7.workers.dev"
DEFAULT_MAIL_DOMAIN = "amazing.local"
WEB_DIR = Path(__file__).resolve().parent.parent / "web"
ADDRESS_RE = re.compile(r"^[a-z0-9._+-]{1,64}@[a-z0-9.-]+\\.[a-z]{2,63}$")

def setting(request: Request, name: str, default: str = "") -> str:
    env=request.scope.get("env")
    value=getattr(env,name,None) if env is not None else None
    return str(value or os.getenv(name,default))

class SendMessage(BaseModel):
    to: list[str] = Field(min_length=1,max_length=20)
    subject: str = Field(max_length=998)
    text: str = Field(max_length=100000)

app=FastAPI(title="Amazing Mail API",version="0.3.0")

async def identity(request: Request):
    authorization=request.headers.get("authorization","")
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(401,"atdev_login_required")
    issuer=setting(request,"ACCOUNTS_ISSUER",DEFAULT_ISSUER).rstrip("/")
    async with httpx.AsyncClient(timeout=8) as client:
        try:
            response=await client.get(issuer+"/oauth/userinfo",headers={"Authorization":authorization})
            response.raise_for_status()
            data=response.json()
        except httpx.HTTPError:
            raise HTTPException(401,"invalid_atdev_session")
    subject=data.get("sub")
    username=(data.get("preferred_username") or data.get("username") or "").lower()
    if not subject or not username or not re.fullmatch(r"[a-z0-9._-]{1,64}",username):
        raise HTTPException(403,"account_missing_mail_username")
    domain=setting(request,"MAIL_DOMAIN",DEFAULT_MAIL_DOMAIN).lower()
    if not re.fullmatch(r"[a-z0-9.-]+\\.[a-z]{2,63}",domain):
        raise HTTPException(503,"invalid_mail_domain_configuration")
    address=f"{username}@{domain}"
    existing=await first(request,"SELECT id,address,display_name FROM mailboxes WHERE account_sub=?",str(subject))
    if existing:
        if existing["address"].lower()!=address:
            collision=await first(request,"SELECT id FROM mailboxes WHERE address=? COLLATE NOCASE AND account_sub<>?",address,str(subject))
            if collision:
                raise HTTPException(409,"mail_address_already_assigned")
            await run(request,"UPDATE mailboxes SET address=?,display_name=? WHERE account_sub=?",address,data.get("name") or username,str(subject))
            existing=await first(request,"SELECT id,address,display_name FROM mailboxes WHERE account_sub=?",str(subject))
        return existing
    try:
        return await first(request,"""INSERT INTO mailboxes(account_sub,address,display_name)
          VALUES(?,?,?) RETURNING id,address,display_name""",str(subject),address,data.get("name") or username)
    except Exception:
        raise HTTPException(409,"mail_address_already_assigned")

def decode_message(row):
    row["recipients"]=json.loads(row.get("recipients") or "[]")
    return row

@app.get("/healthz")
async def healthz(request: Request):
    await first(request,"SELECT 1 AS healthy")
    return {"status":"ok","database":"cloudflare-d1","mail_mode":"internal_only","public_smtp":False,"external_delivery":False}

@app.get("/api/config")
def public_config(request: Request):
    return {"issuer":setting(request,"ACCOUNTS_ISSUER",DEFAULT_ISSUER).rstrip("/"),
            "client_id":setting(request,"OIDC_CLIENT_ID"),"redirect_uri":setting(request,"OIDC_REDIRECT_URI"),
            "mail_domain":setting(request,"MAIL_DOMAIN",DEFAULT_MAIL_DOMAIN),"mail_mode":"internal_only"}

@app.get("/api/me")
async def me(request: Request):
    box=await identity(request)
    return {"address":box["address"],"display_name":box["display_name"],"mail_mode":"internal_only"}

@app.get("/api/inbox")
async def inbox(request: Request,limit:int=50):
    box=await identity(request)
    messages=await rows(request,"""SELECT id,direction,sender,recipients,subject,text_body,received_at,read_at,status
      FROM messages WHERE mailbox_id=? AND direction='inbound' ORDER BY received_at DESC LIMIT ?""",box["id"],max(1,min(limit,100)))
    return {"messages":[decode_message(m) for m in messages]}

@app.get("/api/sent")
async def sent(request: Request,limit:int=50):
    box=await identity(request)
    messages=await rows(request,"""SELECT id,direction,sender,recipients,subject,text_body,received_at,read_at,status
      FROM messages WHERE mailbox_id=? AND direction='outbound' ORDER BY received_at DESC LIMIT ?""",box["id"],max(1,min(limit,100)))
    return {"messages":[decode_message(m) for m in messages]}

@app.get("/api/contacts")
async def contacts(request: Request):
    box=await identity(request)
    return {"contacts":await rows(request,"""SELECT m.address,m.display_name,c.nickname
      FROM contacts c JOIN mailboxes m ON m.id=c.contact_mailbox_id
      WHERE c.mailbox_id=? ORDER BY coalesce(nullif(c.nickname,''),m.display_name,m.address) COLLATE NOCASE""",box["id"])}

@app.get("/api/messages/{message_id}")
async def message(message_id:int,request:Request):
    box=await identity(request)
    row=await first(request,"""SELECT id,direction,sender,recipients,subject,text_body,html_body,received_at,status
      FROM messages WHERE id=? AND mailbox_id=?""",message_id,box["id"])
    if not row:
        raise HTTPException(404,"message_not_found")
    await run(request,"UPDATE messages SET read_at=coalesce(read_at,CURRENT_TIMESTAMP) WHERE id=? AND mailbox_id=?",message_id,box["id"])
    return decode_message(row)

@app.post("/api/send",status_code=201)
async def send(payload:SendMessage,request:Request):
    sender=await identity(request)
    domain=setting(request,"MAIL_DOMAIN",DEFAULT_MAIL_DOMAIN).lower()
    recipients=[value.strip().lower() for value in payload.to]
    if any(not ADDRESS_RE.fullmatch(value) for value in recipients):
        raise HTTPException(422,"invalid_recipient_address")
    if any(value.rsplit("@",1)[1]!=domain for value in recipients):
        raise HTTPException(400,"external_email_not_available_yet")
    if sender["address"].lower() in recipients:
        raise HTTPException(400,"cannot_send_to_self")
    recipient_boxes=[]
    for address in dict.fromkeys(recipients):
        target=await first(request,"SELECT id,address FROM mailboxes WHERE address=? COLLATE NOCASE",address)
        if not target:
            raise HTTPException(404,"amazing_mail_recipient_not_found")
        recipient_boxes.append(target)
    sender_row=await first(request,"""INSERT INTO messages(mailbox_id,direction,sender,recipients,subject,text_body,status)
      VALUES(?,'outbound',?,?,?,?, 'delivered_internal') RETURNING id""",
      sender["id"],sender["address"],json.dumps([x["address"] for x in recipient_boxes]),payload.subject,payload.text)
    for target in recipient_boxes:
        await first(request,"""INSERT INTO messages(mailbox_id,direction,sender,recipients,subject,text_body,status)
          VALUES(?,'inbound',?,?,?,?, 'received') RETURNING id""",
          target["id"],sender["address"],json.dumps([target["address"]]),payload.subject,payload.text)
        await run(request,"""INSERT INTO contacts(mailbox_id,contact_mailbox_id)
          VALUES(?,?) ON CONFLICT(mailbox_id,contact_mailbox_id) DO NOTHING""",sender["id"],target["id"])
        await run(request,"""INSERT INTO contacts(mailbox_id,contact_mailbox_id)
          VALUES(?,?) ON CONFLICT(mailbox_id,contact_mailbox_id) DO NOTHING""",target["id"],sender["id"])
    return {"accepted":True,"message_id":sender_row["id"],"status":"delivered_internal",
            "note":"Delivered to Amazing Mail inboxes. External email is not enabled."}

@app.get("/{asset_path:path}")
async def frontend(asset_path:str,request:Request):
    target=asset_path or "index.html"
    env=request.scope.get("env")
    assets=getattr(env,"ASSETS",None) if env is not None else None
    if assets is not None:
        upstream=await assets.fetch("https://assets.local/"+target)
        return Response(content=await upstream.bytes(),status_code=upstream.status,
                        headers={"content-type":upstream.headers.get("content-type","application/octet-stream")})
    candidate=(WEB_DIR/target).resolve()
    if candidate != WEB_DIR and WEB_DIR not in candidate.parents:
        raise HTTPException(404,"not_found")
    if candidate.is_dir():
        candidate=candidate/"index.html"
    if not candidate.is_file():
        raise HTTPException(404,"not_found")
    return FileResponse(candidate)
