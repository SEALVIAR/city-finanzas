// City06 — captura exclusiva; no contabiliza. Plantilla desactivada 08R.2.4.
const DESPLIEGUE_HABILITADO = false;
function exigirDespliegue_() {
  if (!DESPLIEGUE_HABILITADO) throw new Error("PLANTILLA_APPS_SCRIPT_INACTIVA");
}
const COLS = ['version','bot_id','update_id','message_id','chat_id','sender_id',
  'tipo_update','texto_original_json','fecha_mensaje_utc','fecha_edicion_utc',
  'fecha_recepcion_utc','estado','intentos','lease_id','lease_hasta_utc',
  'proximo_intento_utc','resultado_ref','error_codigo','acuse_estado',
  'acuse_intentos','acuse_proximo_utc','acuse_fecha_utc'];
const I = Object.fromEntries(COLS.map((v,i)=>[v,i]));
const SHEET = 'cola_v1';
const ALLOWED = ['message','edited_message','callback_query'];
const MAX_PAGES = 5, MAX_ROWS = 10000, ACK_LIMIT = 10;

function id_(x) {
  if (!Number.isSafeInteger(x) || x <= 0) throw new Error('ID_INVALIDO');
  return String(x);
}
function utc_(unix) {
  if (!Number.isInteger(unix) || unix <= 0) throw new Error('FECHA_INVALIDA');
  return new Date(unix*1000).toISOString();
}
function key_(r) { return r[I.bot_id]+':'+r[I.update_id]; }
function normalize_(u, cfg, now) {
  const update = id_(u.update_id), m = u.message || u.edited_message;
  if(u.callback_query) {
    const q=u.callback_query,b=q.message;
    if(!b || !b.chat || !b.from || !q.from || b.chat.type!=='private' ||
       q.from.is_bot!==false || String(q.from.id)!==cfg.owner || String(b.chat.id)!==cfg.chat ||
       b.from.is_bot!==true || String(b.from.id)!==cfg.bot ||
       typeof q.id!=='string' || !/^[A-Za-z0-9_-]{1,128}$/.test(q.id) ||
       typeof q.data!=='string' || !/^v11:(?:[cx]:[0-9a-f]{24}|q:[srgimo])$/.test(q.data)) return null;
    return ['1',cfg.bot,update,id_(b.message_id),id_(b.chat.id),id_(q.from.id),
      'callback_query',JSON.stringify({callback_id:q.id,data:q.data}),now,'',now,'PENDIENTE','0',
      '','','','','','PENDIENTE','0','',''];
  }
  if (!m || !m.chat || !m.from || m.chat.type !== 'private' ||
      m.from.is_bot !== false || String(m.from.id) !== cfg.owner ||
      String(m.chat.id) !== cfg.chat) return null;
  const edit = !!u.edited_message;
  const text = typeof m.text === 'string' ? m.text : null;
  // /start es un comando de alta, no un mensaje financiero. No conservar el código de alta.
  if(text!==null && /^\/start(?:\s|$)/.test(text)) return null;
  return ['1',cfg.bot,update,id_(m.message_id),id_(m.chat.id),id_(m.from.id),
    edit?'edited_message':'message',JSON.stringify(text),utc_(m.date),
    edit?utc_(m.edit_date):'',now,text===null?'RECHAZADO':'PENDIENTE','0',
    '','','','',text===null?'TIPO_NO_ADMITIDO':'','PENDIENTE','0','',''];
}
function sameSource_(a,b) {
  // fecha_recepcion/estados cambian; el origen y contenido no.
  // Telegram no proporciona la hora del clic; la recepción original queda congelada.
  if(a[I.tipo_update]==='callback_query' && b[I.tipo_update]==='callback_query')
    return a.slice(0,I.fecha_mensaje_utc).every((x,i)=>String(x)===String(b[i])) && a[I.fecha_edicion_utc]==='' && b[I.fecha_edicion_utc]==='';
  return a.slice(0,I.fecha_recepcion_utc).every((x,i)=>String(x)===String(b[i]));
}
// Núcleo independiente de Google: offset temporal, no se conserva entre corridas.
function capture_(api, store, cfg, now, maxPages) {
  let offset, saved=0, repeats=0, ignored=0;
  for (let page=0; page<maxPages; page++) {
    const req={limit:100,timeout:1,allowed_updates:ALLOWED};
    if(offset!==undefined) req.offset=offset;
    const updates=api('getUpdates',req);
    if(!Array.isArray(updates)) throw new Error('RESPUESTA_INVALIDA');
    if(!updates.length) return {saved,repeats,ignored,drained:true};
    let previous=offset===undefined?0:offset-1;
    for(const u of updates) {
      id_(u.update_id);
      if(u.update_id<=previous) throw new Error('ORDEN_UPDATE_INVALIDO');
      previous=u.update_id;
      const r=normalize_(u,cfg,now());
      if(!r) { ignored++; continue; }
      const old=store.find(key_(r));
      if(old) {
        if(!sameSource_(old,r)) throw new Error('CONFLICTO_ORIGEN');
        repeats++;
      } else {
        store.insert(r); // contrato: retorna solo tras flush y verificación
        saved++;
      }
      // Respuesta visual de mejor esfuerzo, sólo DESPUÉS de guardar. Puede haber expirado.
      if(r[I.tipo_update]==='callback_query') {
        try{api('answerCallbackQuery',{callback_query_id:JSON.parse(r[I.texto_original_json]).callback_id,text:'Acción guardada; pendiente de procesamiento.'});}catch(_){}
      }
    }
    // Solamente una página íntegramente resuelta puede ser confirmada.
    offset=previous+1;
  }
  // Última página sigue sin confirmar en Telegram; se releerá sin duplicar.
  return {saved,repeats,ignored,drained:false};
}
function ackText_(r) {
  if(r[I.tipo_update]==='callback_query') return 'City: acción recibida y guardada. Pendiente de procesamiento; aún no confirma ningún movimiento.';
  if(r[I.texto_original_json]==='null')
    return 'City: formato no admitido. Envía el mensaje como texto.';
  if(r[I.tipo_update]==='edited_message')
    return 'City: edición guardada, pendiente de revisión. No modifica registros financieros.';
  return 'City: mensaje recibido y guardado. Pendiente de procesamiento financiero.';
}
function retryAcks_(api,store,now) {
  const t=now(); let sent=0,failed=0;
  for(const r of store.pendingAcks(t).slice(0,ACK_LIMIT)) {
    let n=Number(r[I.acuse_intentos])+1;
    try {
      api('sendMessage',{chat_id:r[I.chat_id],text:ackText_(r),
        reply_parameters:{message_id:Number(r[I.message_id]),allow_sending_without_reply:true}});
    } catch(e) {
      const delay=Math.max(300,Math.min(3600,300*2**Math.min(n-1,4)),
        Number(e.retryAfter)||0);
      store.ack(key_(r),[n>=10?'ERROR':'PENDIENTE',String(n),
        new Date(Date.parse(t)+delay*1000).toISOString(),'']);
      failed++;
      if(e.retryAfter) break;
      continue;
    }
    // Si esta escritura falla tras sendMessage, el acuse puede repetirse.
    store.ack(key_(r),['ENVIADO',String(n),'',now()]);
    sent++;
  }
  return {sent,failed};
}
function props_(){exigirDespliegue_();return PropertiesService.getScriptProperties();}
function cfg_() {
  const p=props_().getProperties();
  const owner=p.OWNER_USER_ID,chat=p.OWNER_CHAT_ID;
  if(!p.BOT_TOKEN || !p.SPREADSHEET_ID || !p.BOT_ID ||
    !/^\d+$/.test(owner||'') || !/^\d+$/.test(chat||'') || !/^\d+$/.test(p.BOT_ID))
    throw new Error('CONFIGURACION_INCOMPLETA');
  return {token:p.BOT_TOKEN,spreadsheet:p.SPREADSHEET_ID,owner,chat,bot:p.BOT_ID};
}
function api_(token,method,payload) {
  exigirDespliegue_();
  let res;
  try {res=UrlFetchApp.fetch('https://api.telegram.org/bot'+token+'/'+method,{
    method:'post',contentType:'application/json',payload:JSON.stringify(payload),
    muteHttpExceptions:true,followRedirects:false});}
  catch(_) {throw new Error('TELEGRAM_RED');}
  let body; try{body=JSON.parse(res.getContentText());}
  catch(_){throw new Error('TELEGRAM_RESPUESTA_INVALIDA');}
  if(res.getResponseCode()!==200 || body.ok!==true) {
    const e=new Error('TELEGRAM_HTTP_'+String(res.getResponseCode()));
    e.retryAfter=Number(body.parameters && body.parameters.retry_after)||0;
    throw e;
  }
  return body.result;
}
function sheet_(cfg,create=false) {
  exigirDespliegue_();
  const book=SpreadsheetApp.openById(cfg.spreadsheet);
  let sh=book.getSheetByName(SHEET);
  if(!sh && create) sh=book.insertSheet(SHEET);
  if(!sh) throw new Error('COLA_NO_EXISTE');
  if(sh.getLastRow()===0 && create) {
    sh.getRange(1,1,1,COLS.length).setValues([COLS]);sh.setFrozenRows(1);
    SpreadsheetApp.flush();
  }
  if(sh.getLastColumn()!==COLS.length ||
    sh.getRange(1,1,1,COLS.length).getValues()[0].join('|')!==COLS.join('|'))
    throw new Error('ESQUEMA_INCOMPATIBLE');
  return sh;
}
function makeStore_(sh) {
  exigirDespliegue_();
  const rows=new Map();
  const count=sh.getLastRow()-1;
  if(count>MAX_ROWS) throw new Error('LIMITE_COLA_REVISAR');
  if(count>0) sh.getRange(2,1,count,COLS.length).getValues().forEach((v,i)=>{
    const r=v.map(String),k=key_(r);
    if(!/^\d+:\d+$/.test(k)||rows.has(k)) throw new Error('COLA_INCONSISTENTE');
    rows.set(k,{row:i+2,value:r});
  });
  return {
    find(k){return rows.has(k)?rows.get(k).value:null;},
    insert(r){
      if(rows.size>=MAX_ROWS) throw new Error('LIMITE_COLA_REVISAR');
      const row=sh.getLastRow()+1;
      if(row>sh.getMaxRows()) sh.insertRowsAfter(sh.getMaxRows(),100);
      const range=sh.getRange(row,1,1,COLS.length);
      range.setNumberFormat('@');range.setValues([r]);SpreadsheetApp.flush();
      const read=range.getValues()[0].map(String);
      if(!r.every((v,i)=>String(v)===read[i])) throw new Error('LECTURA_NO_COINCIDE');
      rows.set(key_(r),{row,value:read});
    },
    pendingAcks(t){return [...rows.values()].map(x=>x.value).filter(r=>
      r[I.acuse_estado]==='PENDIENTE' && (!r[I.acuse_proximo_utc] || r[I.acuse_proximo_utc]<=t));},
    ack(k,values){
      const entry=rows.get(k),range=sh.getRange(entry.row,I.acuse_estado+1,1,4);
      range.setNumberFormat('@');range.setValues([values]);SpreadsheetApp.flush();
      const read=range.getValues()[0].map(String);
      if(!values.every((v,i)=>String(v)===read[i])) throw new Error('ACUSE_NO_VERIFICADO');
      entry.value.splice(I.acuse_estado,4,...read);
    }
  };
}
function withLock_(f) {
  exigirDespliegue_();
  const lock=LockService.getScriptLock();
  if(!lock.tryLock(1000)) return {omitido:'OCUPADO'};
  try{return f();}finally{lock.releaseLock();}
}
// Manual, solo antes de crear el activador. Enviar /start seguido de código único.
function identificarPropietario() {
  return withLock_(()=>{
    const token=props_().getProperty('BOT_TOKEN');
    if(!token) throw new Error('FALTA_BOT_TOKEN');
    if(api_(token,'getWebhookInfo',{}).url) throw new Error('WEBHOOK_ACTIVO');
    const me=api_(token,'getMe',{});
    const p=props_();p.setProperty('BOT_ID',id_(me.id));
    const code=p.getProperty('BOOTSTRAP_CODE');
    if(!code || code.length<16) throw new Error('FALTA_CODIGO_PRIVADO');
    const updates=api_(token,'getUpdates',{limit:100,timeout:1,allowed_updates:ALLOWED});
    const matches=updates.filter(u=>u.message && u.message.chat.type==='private' &&
      u.message.from && u.message.from.is_bot===false && u.message.text==='/start '+code);
    // Sin contenido ni token. Revisar IDs únicamente en el editor privado.
    if(matches.length!==1) throw new Error('BOOTSTRAP_SIN_COINCIDENCIA_UNICA');
    console.log(JSON.stringify({OWNER_USER_ID:id_(matches[0].message.from.id),
      OWNER_CHAT_ID:id_(matches[0].message.chat.id)}));
  });
}
function inicializarCola() {
  return withLock_(()=>{
    const c=cfg_();
    if(id_(api_(c.token,'getMe',{}).id)!==c.bot) throw new Error('BOT_NO_COINCIDE');
    if(api_(c.token,'getWebhookInfo',{}).url) throw new Error('WEBHOOK_ACTIVO');
    sheet_(c,true); console.log('COLA_INICIALIZADA');
  });
}
function capturarCity() {
  return withLock_(()=>{
    const p=props_(),now=()=>new Date().toISOString();
    if(Number(p.getProperty('RETRY_AFTER_MS')||0)>Date.now()) return {omitido:'BACKOFF'};
    try {
      const c=cfg_(),api=(m,b)=>api_(c.token,m,b);
      if(id_(api('getMe',{}).id)!==c.bot) throw new Error('BOT_NO_COINCIDE');
      const store=makeStore_(sheet_(c));
      const r=capture_(api,store,c,now,MAX_PAGES);
      const a=retryAcks_(api,store,now);
      p.setProperties({LAST_CAPTURE_UTC:now(),LAST_ERROR:'',RETRY_AFTER_MS:'0'});
      console.log(JSON.stringify({captura:r,acuses:a}));return {captura:r,acuses:a};
    }catch(e){
      const message=String(e.message||'');
      const safe=/^[A-Z0-9_]{1,70}$/.test(message)?message:'CAPTURA_FALLIDA';
      p.setProperties({LAST_ERROR:safe,LAST_ERROR_UTC:now(),
        RETRY_AFTER_MS:String(Date.now()+Math.max(300,Number(e.retryAfter)||0)*1000)});
      throw new Error(safe); // no propagar URLs/token/texto de excepciones externas
    }
  });
}
function instalarActivador() {
  return withLock_(()=>{
    cfg_();
    const existing=ScriptApp.getProjectTriggers().filter(t=>t.getHandlerFunction()==='capturarCity');
    if(existing.length>1) throw new Error('ACTIVADORES_DUPLICADOS');
    if(!existing.length) ScriptApp.newTrigger('capturarCity').timeBased().everyMinutes(5).create();
    console.log('ACTIVADOR_CONFIGURADO');
  });
}
function detenerActivador() {
  return withLock_(()=>ScriptApp.getProjectTriggers().filter(t=>
    t.getHandlerFunction()==='capturarCity').forEach(t=>ScriptApp.deleteTrigger(t)));
}
