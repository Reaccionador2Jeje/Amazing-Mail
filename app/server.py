import json
import os
from pathlib import Path
import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, EmailStr, Field
from app.d1 import first, rows, run

DEFAULT_ISSUER = "https://atdev-accounts.cristopheriguaran-7.workers.dev"
DEFAULT_MAIL_DOMAIN = "mail.atdev.local"
WEB_DIR = Path(__file__).resolve().parent.parent / "web"

def setting(request: Request, name: str, default: str = "") -> str:
    env=request.scope.get("env")
    value=getattr(env,name,None) if env is not None else None
    return str(value or os.getenv(name,default))

class SendMessage(BaseModel):
    to: list[EmailStr] = Field(min_length=1,max_length=20)
    subject: str = Field(max_length=998)
    text: str = Field(max_length=100000)

app=FastAPI(title="Amazing Mail API",version="0.2.0")

async def identity(request: Request):
    authorization=request.headers.get("authorization","")
    if not authorization.lower().startswith("bearer "): raise HTTPException(401,"atdev_login_required")
    issuer=setting(request,"ACCOUNTS_ISSUER",DEFAULT_ISSUER).rstrip("/")
    async with httpx.AsyncClient(timeout=8) as client:
        try:
            response=await client.get(issuer+"/oauth/userinfo",headers={"Authorization":authorization})
            response.raise_for_status(); data=response.json()
        except httpx.HTTPError: raise HTTPException(401,"invalid_atdev_session")
    subject=data.get("sub")
    username=(data.get("preferred_username") or data.get("username") or "").lower()
    if not subject or not username or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789._-" for c in username):
        raise HTTPException(403,"account_missing_mail_username")
    domain=setting(request,"MAIL_DOMAIN",DEFAULT_MAIL_DOMAIN).lower()
    return await first(request, """INSERT INTO mailboxes(account_sub,address,display_name) VALUES(?,?,?)
      ON CONFLICT(account_sub) DO UPDATE SET display_name=excluded.display_name
      RETURNING id,address,display_name""",str(subject),f"{username}@{domain}",data.get("name") or username)

def decode_message(row):
    row["recipients"]=json.loads(row.get("recipients") or "[]")
    return row

@app.get("/healthz")
async def healthz(request: Request):
    await first(request,"SELECT 1 AS healthy")
    return {"status":"ok","database":"cloudflare-d1","smtp_ingress":"not_available_on_workers","outbound_delivery":"queued_only"}

@app.get("/api/config")
def public_config(request: Request):
    return {"issuer":setting(request,"ACCOUNTS_ISSUER",DEFAULT_ISSUER).rstrip("/"),
            "client_id":setting(request,"OIDC_CLIENT_ID"),"redirect_uri":setting(request,"OIDC_REDIRECT_URI")}

@app.get("/api/me")
async def me(request: Request):
    box=await identity(request)
    return {"address":box["address"],"display_name":box["display_name"]}

@app.get("/api/inbox")
async def inbox(request: Request,limit:int=50):
    box=await identity(request)
    messages=await rows(request, """SELECT id,direction,sender,recipients,subject,text_body,received_at,read_at,status
      FROM messages WHERE mailbox_id=? ORDER BY received_at DESC LIMIT ?""",box["id"],max(1,min(limit,100)))
    return {"messages":[decode_message(m) for m in messages]}

@app.get("/api/messages/{message_id}")
async def message(message_id:int,request:Request):
    box=await identity(request)
    row=await first(request, """SELECT id,direction,sender,recipients,subject,text_body,html_body,received_at,status
      FROM messages WHERE id=? AND mailbox_id=?""",message_id,box["id"])
    if not row: raise HTTPException(404,"message_not_found")
    await run(request,"UPDATE messages SET read_at=coalesce(read_at,CURRENT_TIMESTAMP) WHERE id=? AND mailbox_id=?",message_id,box["id"])
    return decode_message(row)

@app.post("/api/send",status_code=202)
async def send(payload:SendMessage,request:Request):
    box=await identity(request)
    recipients=[str(x).lower() for x in payload.to]
    row=await first(request, """INSERT INTO messages(mailbox_id,direction,sender,recipients,subject,text_body,status)
      VALUES(?,'outbound',?,?,?,?,'queued') RETURNING id""",
      box["id"],box["address"],json.dumps(recipients),payload.subject,payload.text)
    await run(request,"INSERT INTO outbound_queue(message_id) VALUES(?)",row["id"])
    return {"accepted":True,"message_id":row["id"],"status":"queued","note":"External email delivery is not configured yet."}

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
    if candidate != WEB_DIR and WEB_DIR not in candidate.parents: raise HTTPException(404,"not_found")
    if candidate.is_dir(): candidate=candidate/"index.html"
    if not candidate.is_file(): raise HTTPException(404,"not_found")
    return FileResponse(candidate)
