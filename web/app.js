let token=sessionStorage.getItem('amazing_mail_access')||'',folder='inbox';
const config={issuer:'https://atdev-accounts.cristopheriguaran-7.workers.dev',client_id:'amazing-mail',redirect_uri:'https://amazing-mail.cristopheriguaran-7.workers.dev/'};
const address=document.querySelector('#address'),notice=document.querySelector('#notice'),messages=document.querySelector('#messages'),dialog=document.querySelector('#composer'),loginButton=document.querySelector('#login'),params=new URLSearchParams(location.search);
const enc=bytes=>btoa(String.fromCharCode(...new Uint8Array(bytes))).replaceAll('+','-').replaceAll('/','_').replace(/=+$/,'');
const random=n=>enc(crypto.getRandomValues(new Uint8Array(n)));
async function sha(value){return enc(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value)))}
function showError(message){notice.textContent=message;notice.classList.add('error')}
function showInfo(message){notice.textContent=message;notice.classList.remove('error')}
function bindControls(){
 loginButton.addEventListener('click',startLogin);
 document.querySelector('#compose').addEventListener('click',()=>{if(!token){showError('Primero inicia sesión con AtDev Accounts.');return}dialog.showModal()});
 document.querySelector('#close').addEventListener('click',()=>dialog.close());
 document.querySelector('#refresh').addEventListener('click',load);
 document.querySelector('#sendForm').addEventListener('submit',send);
 document.querySelector('#inboxTab').addEventListener('click',()=>setFolder('inbox'));
 document.querySelector('#sentTab').addEventListener('click',()=>setFolder('sent'));
}
async function init(){
 bindControls();
 if(params.has('code'))await finishLogin();
 if(params.has('error')){showError('AtDev Accounts rechazó o canceló el inicio de sesión: '+params.get('error'));history.replaceState({},'','/')}
 try{
  const response=await fetch('/api/config',{cache:'no-store'});
  if(response.ok){const remote=await response.json();if(remote.issuer)config.issuer=remote.issuer;if(remote.client_id)config.client_id=remote.client_id;if(remote.redirect_uri)config.redirect_uri=remote.redirect_uri}
 }catch(error){showError('No se pudo cargar la configuración del servidor. Se intentará usar la configuración segura integrada.')}
 await load();
}
async function startLogin(){
 loginButton.disabled=true;loginButton.textContent='Conectando…';showInfo('Conectando con AtDev Accounts…');
 try{
  const verifier=random(48),state=random(24);
  sessionStorage.setItem('am_mail_verifier',verifier);sessionStorage.setItem('am_mail_state',state);
  const response=await fetch(config.issuer+'/.well-known/openid-configuration',{cache:'no-store'});
  if(!response.ok)throw Error('AtDev Accounts no respondió ('+response.status+').');
  const metadata=await response.json();
  if(!metadata.authorization_endpoint)throw Error('AtDev Accounts no publicó su dirección de autorización.');
  const url=new URL(metadata.authorization_endpoint);
  const values={client_id:config.client_id,redirect_uri:config.redirect_uri,response_type:'code',scope:'openid profile email',state,code_challenge:await sha(verifier),code_challenge_method:'S256'};
  for(const [key,value] of Object.entries(values))url.searchParams.set(key,value);
  location.assign(url.toString());
 }catch(error){sessionStorage.removeItem('am_mail_verifier');sessionStorage.removeItem('am_mail_state');showError('No se pudo iniciar sesión: '+error.message);loginButton.disabled=false;loginButton.textContent='Entrar con AtDev'}
}
async function finishLogin(){
 if(params.get('state')!==sessionStorage.getItem('am_mail_state')){showError('Falló la validación de seguridad del inicio de sesión. Inténtalo nuevamente.');history.replaceState({},'','/');return}
 try{
  const metadataResponse=await fetch(config.issuer+'/.well-known/openid-configuration',{cache:'no-store'});
  if(!metadataResponse.ok)throw Error('No se pudo consultar AtDev Accounts.');
  const metadata=await metadataResponse.json();
  const body=new URLSearchParams({grant_type:'authorization_code',client_id:config.client_id,code:params.get('code'),redirect_uri:config.redirect_uri,code_verifier:sessionStorage.getItem('am_mail_verifier')||''});
  const response=await fetch(metadata.token_endpoint,{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body});
  const result=await response.json();
  if(!response.ok)throw Error(result.error_description||result.error||'No se pudo validar el código de acceso.');
  token=result.access_token;sessionStorage.setItem('amazing_mail_access',token);showInfo('¡Cuenta AtDev conectada! Cargando tu buzón…');
 }catch(error){showError('Error al completar el inicio de sesión: '+error.message)}
 finally{sessionStorage.removeItem('am_mail_verifier');sessionStorage.removeItem('am_mail_state');history.replaceState({},'','/')}
}
function setFolder(value){folder=value;document.querySelector('#folderTitle').textContent=value==='sent'?'Enviados':'Recibidos';document.querySelector('#inboxTab').classList.toggle('active',value==='inbox');document.querySelector('#sentTab').classList.toggle('active',value==='sent');load()}
async function api(path,options={}){
 const response=await fetch(path,{...options,headers:{...(options.headers||{}),Authorization:'Bearer '+token,'Content-Type':'application/json'}});
 const data=await response.json();if(!response.ok)throw Error(data.detail||'Error de solicitud ('+response.status+')');return data;
}
async function load(){
 if(!token){address.textContent='Sin iniciar sesión';messages.innerHTML='<div class="empty">Inicia sesión para ver tus mensajes.</div>';return}
 try{
  const me=await api('/api/me');address.textContent=me.address;
  const data=await api('/api/'+folder);messages.replaceChildren();
  if(!data.messages.length){messages.innerHTML='<div class="empty">No hay mensajes todavía. Comparte tu dirección Amazing Mail con otros usuarios AtDev.</div>';showInfo('Buzón conectado · todavía no tienes mensajes.');return}
  for(const item of data.messages){
   const row=document.createElement('article');row.className='message';
   const sender=document.createElement('strong');sender.textContent=folder==='sent'?'Para: '+item.recipients.join(', '):item.sender;
   const subject=document.createElement('span');subject.textContent=item.subject||'(sin asunto)';
   const date=document.createElement('time');date.textContent=new Date(item.received_at).toLocaleDateString();
   row.append(sender,subject,date);row.addEventListener('click',async()=>{try{const full=await api('/api/messages/'+item.id);showInfo(full.subject+' — '+full.sender+'\n\n'+full.text_body)}catch(error){showError(error.message)}});
   messages.append(row);
  }
  showInfo('Buzón conectado · '+data.messages.length+' mensaje(s) · correo interno AtDev');
 }catch(error){showError(error.message);messages.innerHTML='<div class="empty">No se pudo cargar este buzón.</div>'}
}
async function send(event){
 event.preventDefault();const form=new FormData(event.currentTarget);
 try{const result=await api('/api/send',{method:'POST',body:JSON.stringify({to:[form.get('to')],subject:form.get('subject'),text:form.get('text')})});dialog.close();showInfo('Mensaje entregado dentro de Amazing Mail. ID '+result.message_id);event.currentTarget.reset();setFolder('sent')}
 catch(error){showError(error.message)}
}
init();
