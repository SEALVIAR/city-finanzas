const assert=require("node:assert/strict");
const w=require("../../automation/n8n/city.workflow.template.json");
const codes=Object.fromEntries(w.nodes.filter(n=>n.type.endsWith(".code")).map(n=>[n.name,n.parameters.jsCode]));
const configurado=codes['Configurar captura unificada'].replace('const ensayoOffline = false;', 'const ensayoOffline = true;');
const cfg=new Function('$','$input','$execution',configurado)(()=>{},null,{mode:'test'})[0].json;
// Sólo para los casos de frontera de ventanas de la batería original.
cfg.desde09="2025-05-01T12:00:00.000Z";cfg.desde10="2025-05-01T13:00:00.000Z";
let outputs={'Configurar captura unificada':cfg};
const row=(i,text,extra={})=>Object.assign(['1','123456789',String(i),String(i),'123456788','123456788','message',JSON.stringify(text),'2025-05-01T15:00:00.000Z','','2025-05-01T15:01:00.000Z','PENDIENTE','0','','','','','','ENVIADO','1','',''],extra);
const all=rows=>({spreadsheetId:cfg.doc,valueRanges:[{range:"cola_v1!A1:V100",majorDimension:"ROWS",values:[cfg.campos,...rows]}]});
const read=(a,f)=>({spreadsheetId:cfg.doc,valueRanges:[{range:"cola_v1!A1:V1",majorDimension:"ROWS",values:[cfg.campos]},{range:a.rango,majorDimension:"ROWS",values:[f]}]});
function run(n,d){const x=new Function('$','$input','$execution',codes[n])(name=>({first:()=>({json:outputs[name]})}),{first:()=>({json:d})},{mode:'test'});outputs[n]=x[0]?.json;return outputs[n];}
let tests=0;function test(n,f){f();tests++;console.log('OK '+n);}
const f=row(2,'/registro\nGASTO | 1500 | demo_efectivo | ficticio');
const a=run('Seleccionar mensaje',all([row(1,'hola'),f,row(3,'/consulta SALDOS')]));
test('elige primer comando registro e ignora texto no admitido',()=>{assert.equal(a.solicitud.message_id,'2');assert.equal(a.clase,'REGISTRO');});
test('clasifica consulta',()=>assert.equal(run('Seleccionar mensaje',all([row(3,'/consulta SALDOS')])).clase,'CONSULTA'));
test('clasifica aclaración',()=>assert.equal(run('Seleccionar mensaje',all([row(4,'ACLARAR 2\nGASTO | 1 | banco | ficticio')])).clase,'RESPUESTA'));
test('admite formato estricto sin prefijo',()=>assert.equal(run('Seleccionar mensaje',all([row(5,'GASTO | 1 | banco | ficticio')])).clase,'REGISTRO'));
test('omite antiguas, editadas, ya procesadas y charla libre',()=>assert.equal(run('Seleccionar mensaje',all([row(3,'/consulta SALDOS',{6:'edited_message'}),row(4,'/consulta SALDOS',{8:'2025-04-30T15:00:00.000Z'}),row(5,'/consulta SALDOS',{11:'PROCESADO'}),row(6,'hola')])),undefined));
test('identidad no autorizada',()=>assert.throws(()=>run('Seleccionar mensaje',all([row(5,'/consulta SALDOS',{5:'999'})])),/IDENTIDAD_NO_AUTORIZADA/));
test('duplicado update',()=>assert.throws(()=>run('Seleccionar mensaje',all([row(5,'GASTO'),row(6,'GASTO',{2:'5'})])),/UPDATE_INVALIDO/));
test('fila cambia antes de procesar',()=>{outputs['Seleccionar mensaje']=a;assert.throws(()=>run('Validar fila de captura',read(a,row(2,'/consulta AYUDA'))),/FILA_MODIFICADA/);});
test('acuse cambia sin bloquear',()=>{outputs['Seleccionar mensaje']=a;assert.deepEqual(run('Validar fila de captura',read(a,row(2,'/registro\nGASTO | 1500 | demo_efectivo | ficticio',{19:'2'}))).solicitud,a.solicitud);});
const ref='tg:v1:'+'a'.repeat(64),lease='b'.repeat(32);
const r={entorno:'ENSAYO_INTEGRACION',clase:'REGISTRO',solo_lectura:false,entrada_ref:ref,resultado_ref:ref,resultado:'CONTABILIZADO',movimientos:1,codigo:null,linea:null,intentos:1,entrega:'RECLAMADA',lease_id:lease,lease_hasta_utc:new Date(Date.now()+120000).toISOString(),mensaje:'✅ City — Confirmación financiera\n\nEntorno: ENSAYO_INTEGRACION\nPrueba <a>&'};
function terminal(r,{entrega='ENVIADA',mid='42'}={}){const x={...r,entrega,telegram_message_id:entrega==='ENVIADA'?mid:null};run('Validar resultado y reserva',x);return run('Validar resultado terminal',x);}
test('reclamo financiero válido escapa y envía',()=>{const b=run('Validar resultado y reserva',r);assert.equal(b.enviar,true);assert.ok(b.texto_html.includes('&lt;a&gt;&amp;'));});
test('resultado clase incongruente',()=>assert.throws(()=>run('Validar resultado y reserva',{...r,clase:'CONSULTA'}),/RESULTADO_NO_VALIDADO/));
test('movimientos cero no puede contabilizar',()=>assert.throws(()=>run('Validar resultado y reserva',{...r,movimientos:0}),/RESULTADO_NO_VALIDADO/));
test('lease vencido',()=>assert.throws(()=>run('Validar resultado y reserva',{...r,lease_hasta_utc:new Date(Date.now()-1000).toISOString()}),/RESERVA_NO_VIGENTE/));
test('en curso no envía',()=>assert.equal(run('Validar resultado y reserva',{...r,entrega:'EN_CURSO'}),undefined));
test('recibo auténtico',()=>{run('Validar resultado y reserva',r);const m=run('Preparar recibo',{message_id:42,chat:{id:123456788,type:'private'},from:{id:123456789,is_bot:true},text:r.mensaje});assert.equal(m.tipo,'ENVIADA');assert.equal(m.entrada_ref,ref);});
test('identidad de Telegram errónea se vuelve incierta',()=>{const m=run('Preparar recibo',{message_id:42,chat:{id:123456788,type:'private'},from:{id:999,is_bot:true},text:r.mensaje});assert.equal(m.tipo,'INCIERTA');});
test('error de Telegram se vuelve incierta',()=>assert.equal(run('Preparar incierta',{}).tipo,'INCIERTA'));
test('terminal no reenvía y cierre correcto',()=>{const t=terminal(r);assert.equal(t.enviar,false);const p=run('Preparar cierre',read(a,f));assert.deepEqual(p.cuerpo.values[0],['PROCESADO','1','','','',ref,'']);assert.equal(run('Verificar cierre',read(a,p.fila_final)).origen_intacto,true);});
test('corte simulado después de entrega no altera fila',()=>{terminal(r);outputs['Validar resultado terminal'].simularFalloCierre=true;assert.throws(()=>run('Preparar cierre',read(a,f)),/ENSAYO_INTEGRACION_FALLO_CIERRE/);outputs['Validar resultado terminal'].simularFalloCierre=false;assert.equal(run('Preparar cierre',read(a,f)).cuerpo.values[0][0],'PROCESADO');});
test('incertidumbre financiera conserva contabilizado',()=>{terminal(r,{entrega:'INCIERTA'});const p=run('Preparar cierre',read(a,f));assert.equal(p.cuerpo.values[0][0],'PROCESADO');assert.equal(p.cuerpo.values[0][6],'CONFIRMACION_ENVIO_INCIERTO');});
test('aviso no contabiliza',()=>{terminal({...r,resultado:'REQUIERE_ACLARACION',movimientos:0,codigo:'IMPORTE_INVALIDO',linea:1});assert.equal(run('Preparar cierre',read(a,f)).cuerpo.values[0][0],'REQUIERE_ACLARACION');});
test('cierre detecta cambio de fila',()=>{terminal(r);assert.throws(()=>run('Preparar cierre',read(a,row(2,'otro mensaje'))),/FILA_MODIFICADA/);});
test('rechazo de aclaración y consulta inválida',()=>{const f2=row(5,'ACLARAR 2\nGASTO'),a2=run('Seleccionar mensaje',all([f2]));run('Validar fila de captura',read(a2,f2));terminal({...r,clase:'RESPUESTA',resultado:'RESPUESTA_RECHAZADA',movimientos:0,codigo:'NUMERO_MOVIMIENTOS_NO_COINCIDE'});assert.equal(run('Preparar cierre',read(a2,f2)).cuerpo.values[0][0],'RECHAZADO');const f3=row(6,'/consulta NO_EXISTE'),a3=run('Seleccionar mensaje',all([f3]));run('Validar fila de captura',read(a3,f3));terminal({...r,clase:'CONSULTA',solo_lectura:true,resultado_ref:'consulta:v1:'+'a'.repeat(64),resultado:'CONSULTA_INVALIDA',movimientos:0,codigo:'CONSULTA_INVALIDA'});assert.equal(run('Preparar cierre',read(a3,f3)).cuerpo.values[0][0],'RECHAZADO');});
test('sólo rutas integradas, sin credenciales ni reintento',()=>{assert.equal(w.active,false);assert.ok(w.nodes.every(n=>!n.credentials&&!n.retryOnFail));assert.deepEqual(w.nodes.filter(n=>n.parameters.url?.includes('backend-demo.invalid:8080')).map(n=>n.parameters.url).sort(),['http://backend-demo.invalid:8080/v1/captura/marcar','http://backend-demo.invalid:8080/v1/captura/procesar']);assert.ok(w.nodes.some(n=>n.type.endsWith('.scheduleTrigger')));});
test('programación inicialmente bloqueada',()=>assert.throws(()=>new Function('$','$input','$execution',configurado)(()=>{},null,{mode:'trigger'}),/AUTOMATICO_NO_AUTORIZADO/));
test('avanzado y ventana independiente',()=>{assert.equal(run('Seleccionar mensaje',all([row(9,'/avanzado\nCOMPRA_CREDITO | 1 | demo_tarjeta_b | Prueba')])).clase,'REGISTRO');assert.equal(run('Seleccionar mensaje',all([row(9,'/avanzado compra',{8:'2025-05-01T11:00:00.000Z'})])),undefined);});
test('rechazo avanzado terminal',()=>{const f2=row(9,'/avanzado NO_EXISTE'),a2=run('Seleccionar mensaje',all([f2]));run('Validar fila de captura',read(a2,f2));const x={...r,resultado:'OPERACION_RECHAZADA',movimientos:0,codigo:'FORMATO_AVANZADO_INVALIDO',linea:1,mensaje:'City — Operacion no admitida\nEntorno: ENSAYO_INTEGRACION\nPrueba'};assert.equal(run('Validar resultado y reserva',x).enviar,true);terminal(x);assert.equal(run('Preparar cierre',read(a2,f2)).cuerpo.values[0][0],'RECHAZADO');});
test('ventana IA y confirmacion',()=>{assert.equal(run('Seleccionar mensaje',all([row(9,'/ia gasté 15 mil')])).clase,'REGISTRO');assert.equal(run('Seleccionar mensaje',all([row(9,'/confirmar 123')])).clase,'REGISTRO');assert.equal(run('Seleccionar mensaje',all([row(9,'/ia viejo',{8:'2025-05-01T12:30:00.000Z'})])),undefined);});
test('propuesta sin movimientos y rechazo IA',()=>{const f2=row(9,'/ia gasté 15 mil'),a2=run('Seleccionar mensaje',all([f2]));run('Validar fila de captura',read(a2,f2));const x={...r,resultado:'IA_PROPUESTA',movimientos:0,mensaje:'City — Propuesta IA\nEntorno: ENSAYO_INTEGRACION\nPrueba\n/confirmar '+'a'.repeat(24)+'\n/cancelar '+'a'.repeat(24)};assert.equal(run('Validar resultado y reserva',x).enviar,true);terminal(x);assert.equal(run('Preparar cierre',read(a2,f2)).cuerpo.values[0][0],'PROCESADO');assert.throws(()=>run('Validar resultado y reserva',{...x,movimientos:1}),/RESULTADO_NO_VALIDADO/);const y={...x,resultado:'IA_RECHAZADA',codigo:'IA_DATOS_INCOMPLETOS_O_INVALIDOS',mensaje:'City — IA no admitida\nEntorno: ENSAYO_INTEGRACION\nPrueba'};assert.equal(run('Validar resultado y reserva',y).enviar,true);terminal(y);assert.equal(run('Preparar cierre',read(a2,f2)).cuerpo.values[0][0],'RECHAZADO');});
test('IA no se admite como registro ordinario',()=>{outputs['Seleccionar mensaje']=a;run('Validar fila de captura',read(a,f));assert.throws(()=>run('Validar resultado y reserva',{...r,resultado:'IA_PROPUESTA',movimientos:0}),/RESULTADO_NO_VALIDADO/);});

test('menu y callback clasificados, ID de mensaje compartido permitido',()=>{
 assert.equal(run('Seleccionar mensaje',all([row(30,'/menu')])).clase,'CONSULTA');
 const cb=row(31,{callback_id:'q-1',data:'v11:c:'+'a'.repeat(24)},{3:'777',6:'callback_query',8:'2025-05-01T15:01:00.000Z'});
 assert.equal(run('Seleccionar mensaje',all([cb,row(32,{callback_id:'q-2',data:'v11:q:s'},{3:'777',6:'callback_query',8:'2025-05-01T15:01:00.000Z'})])).clase,'REGISTRO');
 assert.throws(()=>run('Seleccionar mensaje',all([row(33,{callback_id:'q',data:'GASTO'},{6:'callback_query',8:'2025-05-01T15:01:00.000Z'})])),/CALLBACK_INVALIDO/);
});
test('teclado de propuesta y recibo con datos exactos',()=>{
 const f2=row(40,'/ia prueba'),a2=run('Seleccionar mensaje',all([f2]));run('Validar fila de captura',read(a2,f2));
 const x={...r,resultado:'IA_PROPUESTA',movimientos:0,mensaje:'City — Propuesta IA\nEntorno: ENSAYO_INTEGRACION\nPrueba\n/confirmar '+'a'.repeat(24)+'\n/cancelar '+'a'.repeat(24)};
 const a3=run('Validar resultado y reserva',x),b=a3.teclado.rows[0].row.buttons;
 assert.equal(b[0].additionalFields.callback_data,'v11:c:'+'a'.repeat(24));
 const receipt={message_id:42,chat:{id:123456788,type:'private'},from:{id:123456789,is_bot:true},text:x.mensaje};
 assert.equal(run('Preparar recibo',receipt).tipo,'INCIERTA');
 receipt.reply_markup={inline_keyboard:[b.map(z=>({text:z.text,callback_data:z.additionalFields.callback_data}))]};
 assert.equal(run('Preparar recibo',receipt).tipo,'ENVIADA');
});
test('menú con seis opciones sólo lectura',()=>{
 const f2=row(41,'/menu'),a2=run('Seleccionar mensaje',all([f2]));run('Validar fila de captura',read(a2,f2));
 const x={...r,clase:'CONSULTA',solo_lectura:true,resultado_ref:'consulta:v1:'+'a'.repeat(64),resultado:'CONSULTA',movimientos:0,mensaje:'City — Consulta financiera\nEntorno: ENSAYO_INTEGRACION · Solo lectura\n\nMenú de consultas\nElige una opción.'};
 assert.equal(run('Validar resultado y reserva',x).teclado.rows.flatMap(z=>z.row.buttons).length,6);
});
test("plantilla manual bloqueada sin mutacion de prueba",()=>assert.throws(()=>new Function('$','$input','$execution',codes['Configurar captura unificada'])(()=>{},null,{mode:'test'}),/PLANTILLA_INACTIVA/));
test("plantilla despublicada: IO y horario deshabilitados, sin credenciales, destinos invalid",()=>{
 assert.equal(w.active,false);assert.deepEqual(w.pinData,{});assert.equal(w.nodes.length,24);assert.equal(Object.keys(codes).length,9);
 assert.equal(w.nodes.filter(n=>n.type.endsWith(".httpRequest")).length,7);
 const io=w.nodes.filter(n=>n.type.endsWith(".httpRequest")||n.type.endsWith(".telegram")||n.type.endsWith(".scheduleTrigger"));
 assert.equal(io.length,11);assert.ok(io.every(n=>n.disabled===true));
 assert.ok(w.nodes.every(n=>!n.credentials&&!n.retryOnFail));
 assert.ok(w.settings.saveDataErrorExecution==="none"&&w.settings.saveDataSuccessExecution==="none"&&w.settings.saveManualExecutions===false&&w.settings.saveExecutionProgress===false);
 assert.ok(cfg.base.startsWith("https://cola-demo.invalid/"));assert.ok(cfg.url_lectura.startsWith("https://cola-demo.invalid/"));
 const nombres=new Set(w.nodes.map(n=>n.name));assert.equal(nombres.size,24);
 for(const [origen,conex] of Object.entries(w.connections)){
   assert.ok(nombres.has(origen));for(const rama of conex.main)for(const e of rama)assert.ok(nombres.has(e.node));
 }
 assert.ok(!JSON.stringify(w).includes("sheets.googleapis.com"));assert.ok(!JSON.stringify(w).includes("backend-prod"));
});
test("rechaza resultado de otro entorno",()=>{outputs['Seleccionar mensaje']=a;run('Validar fila de captura',read(a,f));assert.throws(()=>run('Validar resultado y reserva',{...r,entorno:'PRODUCCION'}),/RESULTADO_NO_VALIDADO/);});
assert.equal(tests,36);console.log("WORKFLOW_OFFLINE_OK: "+tests+"/"+tests);
