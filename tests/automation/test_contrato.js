"use strict";
// Cruce de lenguajes. Los resultados y marcas proceden del backend Python real de ensayo.
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
const w=require("../../automation/n8n/city.workflow.template.json");
const codes=Object.fromEntries(w.nodes.filter(n=>n.type.endsWith(".code")).map(n=>[n.name,n.parameters.jsCode]));
const src=fs.readFileSync(require("node:path").join(__dirname,"../../automation/apps_script/Code.gs"),"utf8");
const contexto=vm.createContext({});
vm.runInContext(src+"\nthis.test={normalize_,COLS};",contexto);
const {normalize_,COLS}=contexto.test;
const cfgCode=codes["Configurar captura unificada"].replace("const ensayoOffline = false;","const ensayoOffline = true;");
assert.notEqual(cfgCode,codes["Configurar captura unificada"]);
const config=new Function("$","$input","$execution",cfgCode)(()=>{},null,{mode:"test"})[0].json;
assert.deepEqual(Array.from(COLS),config.campos);

module.exports=function probarContrato(vectores){
 assert.equal(vectores.length,3);
 for(const v of vectores){
   const salidas={"Configurar captura unificada":config};
   class Reloj extends Date {static now(){return v.reloj_ms;}}
   const run=(name,data)=>{
     const result=new Function("$","$input","$execution","Date",codes[name])(
       n=>({first:()=>({json:salidas[n]})}),{first:()=>({json:data})},{mode:"test"},Reloj);
     salidas[name]=result[0]?.json;return salidas[name];
   };
   const fila=Array.from(normalize_(v.update,{owner:config.chat,chat:config.chat,bot:config.bot},v.recepcion));
   assert.equal(fila.length,22);assert.equal(fila[11],"PENDIENTE");
   const all={spreadsheetId:config.doc,valueRanges:[{range:"cola_v1!A1:V100",majorDimension:"ROWS",values:[config.campos,fila]}]};
   const candidato=run("Seleccionar mensaje",all);
   assert.equal(candidato.clase,v.resultado.clase);
   assert.deepEqual(candidato.solicitud,v.solicitud,"APPS_SCRIPT_N8N_BACKEND_NO_COINCIDEN");
   assert.equal(candidato.rangoCierre,"cola_v1!L2:R2");
   const leer=rows=>({spreadsheetId:config.doc,valueRanges:[
      {range:"cola_v1!A1:V1",majorDimension:"ROWS",values:[config.campos]},
      {range:candidato.rango,majorDimension:"ROWS",values:[rows]}
   ]});
   run("Validar fila de captura",leer(fila));
   const envio=run("Validar resultado y reserva",v.resultado);
   assert.equal(envio.enviar,true);
   let teclado=envio.teclado.rows.map(x=>x.row.buttons.map(b=>({text:b.text,callback_data:b.additionalFields.callback_data})));
   if(v.resultado.resultado==="IA_PROPUESTA"){
     const code=v.resultado.entrada_ref.split(":")[2].slice(0,24);
     assert.deepEqual(teclado.flat().map(x=>x.callback_data),["v11:c:"+code,"v11:x:"+code]);
   }else if(v.resultado.clase==="CONSULTA"){
     assert.deepEqual(teclado.flat().map(x=>x.callback_data),["v11:q:s","v11:q:r","v11:q:g","v11:q:i","v11:q:m","v11:q:o"]);
   }else assert.deepEqual(teclado,[]);
   const recibo={message_id:Number(v.marca.telegram_message_id),chat:{id:Number(config.chat),type:"private"},
                 from:{id:Number(config.bot),is_bot:true},text:v.resultado.mensaje};
   if(teclado.length)recibo.reply_markup={inline_keyboard:teclado};
   const marca=run("Preparar recibo",recibo);
   assert.deepEqual(marca,v.marca,"RECIBO_N8N_BACKEND_NO_COINCIDE");
   run("Validar resultado terminal",v.terminal);
   const cierre=run("Preparar cierre",leer(fila));
   assert.equal(cierre.fila_final[11],"PROCESADO");
   assert.deepEqual(cierre.fila_final.slice(0,11),fila.slice(0,11));
   assert.deepEqual(cierre.fila_final.slice(18),fila.slice(18));
   const confirmado=run("Verificar cierre",leer(cierre.fila_final));
   assert.equal(confirmado.origen_intacto,true);
   assert.equal(confirmado.resultado,v.resultado.resultado);
   assert.equal(confirmado.movimientos,v.resultado.movimientos);
   assert.equal(confirmado.entrega,"ENVIADA");
   assert.equal(confirmado.resultado_ref,v.resultado.resultado_ref);
   assert.equal(run("Validar resultado y reserva",v.repetido).enviar,false);
   console.log("OK contrato Apps Script → n8n → Python → cierre",v.nombre);
 }
 console.log("CONTRATO_AUTOMATIZACION_OK: 3/3");
};
