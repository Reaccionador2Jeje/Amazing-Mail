import os, asyncio, threading
from contextlib import asynccontextmanager
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr

import httpx
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from aiosmtpd.controller import Controller
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field

DB=os.getenv('DATABASE_URL','')
DOMAIN=os.getenv('MAIL_DOMAIN','mail.atdev.local').lower()
ISSUER=os.getenv('ACCOUNTS_ISSUER','https://atdev-accounts.cristopheriguaran-7.workers.dev').rstrip('/')
SMTP_HOST=os.getenv('SMTP_HOST','0.0.0.0'); SMTP_PORT=int(os.getenv('SMTP_PORT','2525'))
POOL=None; SMTP=None

class SendMessage(BaseModel):
    to: list[EmailStr] = Field(min_length=1,max_length=20)
    subject: str = Field(max_length=998)
    text: str = Field(max_length=100000)

class InboundHandler:
    async def handle_RCPT(self, server, session, envelope, address, rcpt_options):
        target=address.lower()
        if not target.endswith('@'+DOMAIN): return '550 recipient domain not hosted here'
        with POOL.connection() as conn:
            found=conn.execute('SELECT id FROM mailboxes WHERE address=%s',(target,)).fetchone()
        if not found: return '550 mailbox unavailable'
        envelope.rcpt_tos.append(target)
        return '250 OK'
    async def handle_DATA(self, server, session, envelope):
        parsed=BytesParser(policy=policy.default).parsebytes(envelope.content)
        sender=parseaddr(envelope.mail_from)[1].lower()
        text_part=''; html_part=''
        if parsed.is_multipart():
            for part in parsed.walk():
                if part.get_content_type()=='text/plain' and not text_part:
                    try: text_part=part.get_content()
                    except Exception: pass
                elif part.get_content_type()=='text/html' and not html_part:
                    try: html_part=part.get_content()
                    except Exception: pass
        else:
            try:
                body=parsed.get_content()
                if parsed.get_content_type()=='text/html': html_part=body
                else: text_part=body
            except Exception: pass
        with POOL.connection() as conn:
            for recipient in envelope.rcpt_tos:
                box=conn.execute('SELECT id FROM mailboxes WHERE address=%s',(recipient,)).fetchone()
                if box:
                    conn.execute('INSERT INTO messages(mailbox_id,direction,message_id,sender,recipients,subject,text_body,html_body,raw_message,status) VALUES(%s,\'inbound\',%s,%s,%s,%s,%s,%s,%s,\'received\')',
                      (box['id'],str(parsed.get('Message-ID','')),sender,envelope.rcpt_tos,str(parsed.get('Subject','')),text_part,html_part,envelope.content.decode('utf-8','replace')))
        return '250 Message accepted for delivery'

@asynccontextmanager
async def lifespan(app):
    global POOL,SMTP
    if DB:
        POOL=ConnectionPool(DB,min_size=1,max_size=10,kwargs={'row_factory':dict_row},open=True)
        with POOL.connection() as conn: conn.execute(open('schema.sql',encoding='utf-8').read())
        SMTP=Controller(InboundHandler(),hostname=SMTP_HOST,port=SMTP_PORT)
        SMTP.start()
    yield
    if SMTP: SMTP.stop()
    if POOL: POOL.close()

app=FastAPI(title='Amazing Mail API',version='0.1.0',lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=os.getenv('ALLOWED_ORIGINS','*').split(','),allow_methods=['GET','POST'],allow_headers=['Authorization','Content-Type'])

async def identity(request):
    auth=request.headers.get('authorization','')
    if not auth.lower().startswith('bearer '): raise HTTPException(401,'atdev_login_required')
    async with httpx.AsyncClient(timeout=8) as client:
        try:
            res=await client.get(ISSUER+'/oauth/userinfo',headers={'Authorization':auth}); res.raise_for_status(); data=res.json()
        except httpx.HTTPError: raise HTTPException(401,'invalid_atdev_session')
    sub=data.get('sub'); username=(data.get('preferred_username') or data.get('username') or '').lower()
    if not sub or not username or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789._-' for c in username): raise HTTPException(403,'account_missing_mail_username')
    address=f'{username}@{DOMAIN}'
    with POOL.connection() as conn:
        box=conn.execute('INSERT INTO mailboxes(account_sub,address,display_name) VALUES(%s,%s,%s) ON CONFLICT(account_sub) DO UPDATE SET display_name=excluded.display_name RETURNING id,address,display_name',(sub,address,data.get('name') or username)).fetchone()
    return box

@app.get('/healthz')
def healthz():
    if not POOL: raise HTTPException(503,'database_not_configured')
    with POOL.connection() as conn: conn.execute('SELECT 1')
    return {'status':'ok','database':'ok','smtp_ingress':'running' if SMTP else 'disabled','mail_domain':DOMAIN}

@app.get('/api/me')
async def me(request:Request):
    box=await identity(request); return {'address':box['address'],'display_name':box['display_name']}

@app.get('/api/inbox')
async def inbox(request:Request,limit:int=50):
    box=await identity(request)
    with POOL.connection() as conn:
        rows=conn.execute('SELECT id,direction,sender,recipients,subject,text_body,received_at,read_at,status FROM messages WHERE mailbox_id=%s ORDER BY received_at DESC LIMIT %s',(box['id'],max(1,min(limit,100)))).fetchall()
    return {'messages':rows}

@app.get('/api/messages/{message_id}')
async def message(message_id:int,request:Request):
    box=await identity(request)
    with POOL.connection() as conn:
        row=conn.execute('SELECT id,direction,sender,recipients,subject,text_body,html_body,received_at,status FROM messages WHERE id=%s AND mailbox_id=%s',(message_id,box['id'])).fetchone()
        if not row: raise HTTPException(404,'message_not_found')
        conn.execute('UPDATE messages SET read_at=coalesce(read_at,now()) WHERE id=%s',(message_id,))
    return row

@app.post('/api/send',status_code=202)
async def send(payload:SendMessage,request:Request):
    box=await identity(request)
    recipients=[str(x).lower() for x in payload.to]
    with POOL.connection() as conn:
        row=conn.execute('INSERT INTO messages(mailbox_id,direction,sender,recipients,subject,text_body,status) VALUES(%s,\'outbound\',%s,%s,%s,%s,\'queued\') RETURNING id',(box['id'],box['address'],recipients,payload.subject,payload.text)).fetchone()
        conn.execute('INSERT INTO outbound_queue(message_id) VALUES(%s)',(row['id'],))
    return {'accepted':True,'message_id':row['id'],'status':'queued','note':'Delivery worker is not enabled yet.'}

app.mount('/',StaticFiles(directory='web',html=True),name='web')
