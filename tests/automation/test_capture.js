const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const src=fs.readFileSync(__dirname+'/../../automation/apps_script/Code.gs','utf8');
const ctx=vm.createContext({});vm.runInContext(src+'\nthis.test={capture_,normalize_,retryAcks_,I,COLS,key_};',ctx);
const {capture_,normalize_,retryAcks_,I,COLS,key_}=ctx.test;
const cfg={owner:'123',chat:'123',bot:'999'}, now=()=> '2025-05-02T20:00:00.000Z';
function upd(id,text='Gasto ficticio 5000',mod={}) {
  return {update_id:id,message:{message_id:id,chat:{id:123,type:'private'},
    from:{id:123,is_bot:false},date:1746216000,text,...mod}};
}
function store() {
  const rows=new Map();
  return {rows,find:k=>rows.get(k),insert:r=>rows.set(key_(r),Array.from(r)),
    pendingAcks:t=>[...rows.values()].filter(r=>r[I.acuse_estado]==='PENDIENTE'&&
      (!r[I.acuse_proximo_utc]||r[I.acuse_proximo_utc]<=t)),
    ack:(k,vals)=>rows.get(k).splice(I.acuse_estado,4,...vals)};
}
function telegram(updates) {
  let backlog=updates.slice(),calls=[];
  const api=(m,p)=>{
    calls.push([m,p]);
    if(m==='sendMessage'||m==='answerCallbackQuery') return {};
    if(p.offset!==undefined) backlog=backlog.filter(u=>u.update_id>=p.offset);
    return backlog.slice(0,100);
  };
  return {api,calls,backlog:()=>backlog};
}
let count=0;
function test(name,fn){fn();console.log('OK '+name);count++;}
test('captura y confirmación de página solo tras persistencia',()=>{
  const s=store(),t=telegram([upd(10)]);
  capture_(t.api,s,cfg,now,5);
  assert.equal(s.rows.size,1);assert.equal(t.backlog().length,0);
  assert.equal(t.calls[1][1].offset,11);
  assert.equal([...s.rows.values()][0][I.estado],'PENDIENTE');
});
test('fallo antes de escribir no confirma el update',()=>{
  const s=store(),t=telegram([upd(10)]);
  s.insert=()=>{throw Error('fallo simulado');};
  assert.throws(()=>capture_(t.api,s,cfg,now,5));
  assert.equal(t.calls.length,1);assert.equal(t.backlog().length,1);
});
test('caída después de guardar antes de confirmar: relectura sin duplicado',()=>{
  const s=store(),t=telegram([upd(10)]);
  capture_(t.api,s,cfg,now,1);
  assert.equal(t.backlog().length,1);
  const r=capture_(t.api,s,cfg,now,5);
  assert.equal(r.repeats,1);assert.equal(s.rows.size,1);assert.equal(t.backlog().length,0);
});
test('fallo parcial de página y recuperación',()=>{
  const s=store(),t=telegram([upd(10),upd(11)]);
  const insert=s.insert;s.insert=r=>{if(r[I.update_id]==='11') throw Error('fallo');insert(r);};
  assert.throws(()=>capture_(t.api,s,cfg,now,5));
  assert.equal(s.rows.size,1);assert.equal(t.backlog().length,2);
  s.insert=insert;capture_(t.api,s,cfg,now,5);assert.equal(s.rows.size,2);
});
test('paginación 205 updates',()=>{
  const s=store(),t=telegram(Array.from({length:205},(_,i)=>upd(i+1)));
  capture_(t.api,s,cfg,now,5);assert.equal(s.rows.size,205);assert.equal(t.backlog().length,0);
  assert.equal(t.calls.length,4);
});
test('dos textos iguales con distintos IDs no se fusionan',()=>{
  const s=store(),t=telegram([upd(10),upd(11)]);
  capture_(t.api,s,cfg,now,5);assert.equal(s.rows.size,2);
});
test('remitente ajeno, grupo y bot descartados',()=>{
  const s=store(),t=telegram([upd(10,'x',{from:{id:44,is_bot:false}}),
    upd(11,'x',{chat:{id:123,type:'group'}}),upd(12,'x',{from:{id:123,is_bot:true}})]);
  const r=capture_(t.api,s,cfg,now,5);assert.equal(r.ignored,3);assert.equal(s.rows.size,0);
});
test('edición conserva el mismo message_id y un update distinto',()=>{
  const s=store(),m=upd(10);
  const edit={update_id:11,edited_message:{...m.message,text:'editado',edit_date:1746216010}};
  capture_(telegram([m,edit]).api,s,cfg,now,5);
  assert.equal(s.rows.size,2);assert.equal(s.rows.get('999:11')[I.message_id],'10');
  assert.equal(s.rows.get('999:11')[I.tipo_update],'edited_message');
});
test('texto fórmula permanece JSON literal reversible',()=>{
  const r=normalize_(upd(10,'=IMPORTXML("x","y")\ntexto'),cfg,now());
  assert.equal(r[I.texto_original_json][0],'"');
  assert.equal(JSON.parse(r[I.texto_original_json]),'=IMPORTXML("x","y")\ntexto');
  assert.equal(r.length,COLS.length);
});
test('no texto se conserva solo como metadatos y rechazo',()=>{
  const r=normalize_(upd(10,undefined,{text:undefined,photo:[{file_id:'privado'}]}),cfg,now());
  assert.equal(r[I.texto_original_json],'null');assert.equal(r[I.estado],'RECHAZADO');
  assert(!r.includes('privado'));
});
test('comando /start con código no se almacena',()=>{
  assert.equal(normalize_(upd(1,'/start secreto-ficticio'),cfg,now()),null);
});
test('sin offset persistente: identificador nuevo menor tras inactividad',()=>{
  const s=store();capture_(telegram([upd(10000)]).api,s,cfg,now,5);
  capture_(telegram([upd(15)]).api,s,cfg,now,5);assert.equal(s.rows.size,2);
});
test('conflicto de contenido para misma clave detiene confirmación',()=>{
  const s=store();capture_(telegram([upd(10)]).api,s,cfg,now,5);
  const t=telegram([upd(10,'otro')]);
  assert.throws(()=>capture_(t.api,s,cfg,now,5),/CONFLICTO_ORIGEN/);
  assert.equal(t.backlog().length,1);
});
test('acuse después de persistencia y no repite cuando marcado',()=>{
  const s=store(),t=telegram([upd(10)]);
  capture_(t.api,s,cfg,now,5);retryAcks_(t.api,s,now);retryAcks_(t.api,s,now);
  assert.equal(t.calls.filter(x=>x[0]==='sendMessage').length,1);
  assert.equal(s.rows.get('999:10')[I.acuse_estado],'ENVIADO');
});
test('acuse fallido conserva fila, programa reintento y después lo envía',()=>{
  const s=store(),t=telegram([upd(10)]);
  capture_(t.api,s,cfg,now,5);
  retryAcks_(()=>{throw Error('fallo de red');},s,now);
  assert.equal(s.rows.size,1);assert.equal(s.rows.get('999:10')[I.acuse_estado],'PENDIENTE');
  assert.equal(retryAcks_(t.api,s,now).sent,0);
  retryAcks_(t.api,s,()=> '2025-05-02T20:05:01.000Z');
  assert.equal(s.rows.get('999:10')[I.acuse_estado],'ENVIADO');
});
test('429 respeta retry_after y conserva pendiente',()=>{
  const s=store();capture_(telegram([upd(10)]).api,s,cfg,now,5);
  retryAcks_(()=>{const e=Error('429');e.retryAfter=800;throw e;},s,now);
  assert.equal(s.rows.get('999:10')[I.acuse_proximo_utc],'2025-05-02T20:13:20.000Z');
});

const click=(i,data='v11:c:'+'a'.repeat(24))=>({update_id:i,callback_query:{id:'callback-'+i,from:{id:123,is_bot:false},message:{message_id:777,chat:{id:123,type:'private'},from:{id:999,is_bot:true}},data}});
test('callback autorizado conserva datos y usa recepción',()=>{
 const r=normalize_(click(20),cfg,now());assert.equal(r[I.tipo_update],'callback_query');assert.equal(r[I.message_id],'777');assert.equal(r[I.fecha_mensaje_utc],now());
 assert.equal(JSON.parse(r[I.texto_original_json]).data,'v11:c:'+'a'.repeat(24));
});
test('callback de otro bot, usuario o comando rechazado',()=>{
 let u=click(20);u.callback_query.message.from.id=888;assert.equal(normalize_(u,cfg,now()),null);
 u=click(20);u.callback_query.from.id=456;assert.equal(normalize_(u,cfg,now()),null);
 assert.equal(normalize_(click(20,'/ia gasto'),cfg,now()),null);
});
test('callback redelivery conserva primera fecha sin duplicar',()=>{
 const s=store(),t=telegram([click(20)]);
 capture_(t.api,s,cfg,now,1);
 const r=capture_(t.api,s,cfg,()=> '2025-05-02T20:05:00.000Z',5);
 assert.equal(r.repeats,1);assert.equal(s.rows.size,1);assert.equal([...s.rows.values()][0][I.fecha_recepcion_utc],now());
});
test('funciones de despliegue y adaptadores bloqueados antes de tocar servicios',()=>{
 const no=()=>{throw Error("SERVICIO_REAL_NO_PERMITIDO");};
 const c=vm.createContext({PropertiesService:{getScriptProperties:no},UrlFetchApp:{fetch:no},SpreadsheetApp:{openById:no,flush:no},LockService:{getScriptLock:no},ScriptApp:{getProjectTriggers:no,newTrigger:no}});
 vm.runInContext(src,c);
 for(const exp of ['identificarPropietario()','inicializarCola()','capturarCity()','instalarActivador()','detenerActivador()','props_()','api_("","getMe",{})','sheet_({})','makeStore_({})','withLock_(()=>{})']){
   assert.throws(()=>vm.runInContext(exp,c),/PLANTILLA_APPS_SCRIPT_INACTIVA/);
 }
});
test('propiedades de ejemplo no tienen valores',()=>{
 const e=require("../../automation/apps_script/properties.example.json");
 assert.equal(Object.keys(e).length,6);assert.ok(Object.values(e).every(x=>x===""));
});
assert.equal(count,21);console.log("APPS_SCRIPT_OFFLINE_OK: "+count+"/"+count);
