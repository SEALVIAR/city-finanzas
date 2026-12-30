"""Outbox de consultas de captura. SQLite lateral, NUNCA el libro financiero."""
import hashlib,json,re,secrets,sqlite3
from contextlib import closing
from datetime import datetime,timezone,timedelta
from pathlib import Path
import os
from city04.db import conectar,canon,ErrorCity,transaccion
from avisos_aclaracion import _verificar_base
from reconciliacion import identidad,clave,IDENTIDAD
from registro import instante,Conflicto,BOT_DEMO,CHAT_DEMO
from consultas07 import ejecutar,AYUDA
from outbox import utc
CAMPOS=set(IDENTIDAD)|{"sender_id","texto_original_json","fecha_mensaje_utc","fecha_recepcion_utc"}
REF=re.compile(r"consulta:v1:[0-9a-f]{64}")
LEASE=re.compile(r"[0-9a-f]{32}")
MID=re.compile(r"[1-9][0-9]{0,19}")
def lateral(ruta):
    from entorno_prod import estado_dir
    p=estado_dir(ruta)/"city08r_demo_lateral.sqlite3"
    if p.is_symlink() or p.resolve()==Path(ruta).resolve() or (p.exists() and os.path.samefile(p,ruta)):raise ErrorCity("LATERAL_DEMO_INVALIDO")
    return p
def _guardia(ruta):
    with closing(conectar(ruta,lectura=True)) as c:_verificar_base(c)
def _abrir(ruta):
    c=conectar(lateral(ruta))
    c.execute("""CREATE TABLE IF NOT EXISTS consultas_envio_v1(
      ref TEXT PRIMARY KEY, entrada_sha TEXT NOT NULL, mensaje TEXT NOT NULL,
      resultado TEXT NOT NULL CHECK(resultado IN ('CONSULTA','CONSULTA_INVALIDA')),
      estado TEXT NOT NULL CHECK(estado IN ('ENVIANDO','ENVIADA','INCIERTA')),
      lease_id TEXT UNIQUE NOT NULL, lease_hasta TEXT NOT NULL,
      telegram_message_id TEXT, creado_utc TEXT NOT NULL, actualizado_utc TEXT NOT NULL
    ) STRICT""")
    return c
def _entrada(d):
    if type(d) is not dict or set(d)!=CAMPOS:raise ErrorCity("CAMPOS_INVALIDOS")
    ids=identidad({k:d[k] for k in IDENTIDAD})
    if ids["tipo_update"] not in ("message","callback_query") or d["sender_id"]!=ids["chat_id"] or ids["bot_id"]==ids["chat_id"] or ids["bot_id"]==BOT_DEMO or ids["chat_id"]==CHAT_DEMO:
        raise ErrorCity("IDENTIDAD_NO_ADMITIDA")
    if instante(d["fecha_recepcion_utc"])<instante(d["fecha_mensaje_utc"]):raise ErrorCity("FECHAS_INVALIDAS")
    s=d["texto_original_json"]
    if type(s) is not str or len(s)>1500:raise ErrorCity("TEXTO_INVALIDO")
    from interaccion11 import comando
    from registro import validar_entrada
    if ids["tipo_update"]=="callback_query":validar_entrada(d,callback=True)
    t=comando(d)
    if type(t) is not str or not re.match(r"^/consulta(?: |$)",t,re.I):raise ErrorCity("NO_ES_CONSULTA")
    ref="consulta:v1:"+clave(ids).split(":")[-1];h=hashlib.sha256(canon(d).encode()).hexdigest()
    return ref,h,t[len("/consulta"):].strip() or "AYUDA"
def _salida(r,estado=None):
    return {"entorno":"ENSAYO_INTEGRACION","solo_lectura":True,"resultado_ref":r["ref"],"estado":estado or r["estado"],"resultado":r["resultado"],
        "intentos":1,"telegram_message_id":r["telegram_message_id"]}
def reclamar(ruta,d,*,reloj=None):
    ref,h,cmd=_entrada(d);_guardia(ruta)
    t=reloj or datetime.now(timezone.utc);ahora=utc(t)
    with closing(_abrir(ruta)) as c,transaccion(c):
        r=c.execute("SELECT * FROM consultas_envio_v1 WHERE ref=?",(ref,)).fetchone()
        if r:
            if r["entrada_sha"]!=h:raise Conflicto("IDENTIDAD_CONSULTA_YA_USADA")
            if r["estado"]=="ENVIANDO":
                if r["lease_hasta"]>ahora:return _salida(r,"EN_CURSO")
                c.execute("UPDATE consultas_envio_v1 SET estado='INCIERTA',actualizado_utc=? WHERE ref=?",(ahora,ref))
                r=c.execute("SELECT * FROM consultas_envio_v1 WHERE ref=?",(ref,)).fetchone()
            return _salida(r)
        try:
            if d["tipo_update"]=="callback_query":
                from interaccion11 import MENU_TEXTO
                menus=c.execute("SELECT mensaje FROM consultas_envio_v1 WHERE telegram_message_id=? AND estado='ENVIADA'",(d["message_id"],)).fetchall()
                if len(menus)!=1 or not menus[0][0].startswith(MENU_TEXTO):raise ErrorCity("CONSULTA_INVALIDA")
            q=ejecutar(ruta,{"comando":cmd});mensaje=q["mensaje"];resultado="CONSULTA"
        except ErrorCity as exc:
            # Base e infraestructura inciertas no se clasifican como comando inválido.
            if str(exc) not in ("CONSULTA_INVALIDA","CUENTA_NO_ADMITIDA","RESPUESTA_SUPERA_LIMITE_ACOTAR","Fecha ISO local YYYY-MM-DD requerida","Fecha ISO local requerida"):raise
            mensaje="City — Consulta financiera\nEntorno: ENSAYO_INTEGRACION · Solo lectura\n\nConsulta no admitida. Usa /consulta AYUDA para ver las opciones.\n\nConsulta del libro registrado; puede faltar actividad aún no registrada."
            resultado="CONSULTA_INVALIDA"
        lease=secrets.token_hex(16);vence=utc(t+timedelta(seconds=120))
        c.execute("INSERT INTO consultas_envio_v1 VALUES (?,?,?,?,'ENVIANDO',?,?,NULL,?,?)",(ref,h,mensaje,resultado,lease,vence,ahora,ahora))
        r=c.execute("SELECT * FROM consultas_envio_v1 WHERE ref=?",(ref,)).fetchone()
        return dict(_salida(r,"RECLAMADA"),mensaje=mensaje,lease_id=lease,lease_hasta_utc=vence)
def marcar(ruta,d,*,reloj=None):
    _guardia(ruta)
    if type(d) is not dict or d.get("tipo") not in ("ENVIADA","INCIERTA"):raise ErrorCity("MARCA_INVALIDA")
    campos={"resultado_ref","lease_id","tipo"}|({"telegram_message_id"} if d["tipo"]=="ENVIADA" else set())
    if set(d)!=campos or not isinstance(d["resultado_ref"],str) or not REF.fullmatch(d["resultado_ref"]) or not isinstance(d["lease_id"],str) or not LEASE.fullmatch(d["lease_id"]):raise ErrorCity("MARCA_INVALIDA")
    mid=d.get("telegram_message_id")
    if d["tipo"]=="ENVIADA" and (not isinstance(mid,str) or not MID.fullmatch(mid)):raise ErrorCity("RECIBO_INVALIDO")
    ref=d["resultado_ref"];t=utc(reloj)
    with closing(_abrir(ruta)) as c,transaccion(c):
        r=c.execute("SELECT * FROM consultas_envio_v1 WHERE ref=?",(ref,)).fetchone()
        if not r or r["lease_id"]!=d["lease_id"]:raise Conflicto("LEASE_INCORRECTO")
        if r["estado"]==d["tipo"] and r["telegram_message_id"]==mid:return _salida(r)
        if r["estado"]=="ENVIADA" or (r["estado"]=="INCIERTA" and d["tipo"]!="ENVIADA"):raise Conflicto("MARCA_INCOMPATIBLE")
        if mid and c.execute("SELECT 1 FROM consultas_envio_v1 WHERE telegram_message_id=? AND ref<>?",(mid,ref)).fetchone():raise Conflicto("RECIBO_REUTILIZADO")
        c.execute("UPDATE consultas_envio_v1 SET estado=?,telegram_message_id=?,actualizado_utc=? WHERE ref=?",(d["tipo"],mid,t,ref))
        return _salida(c.execute("SELECT * FROM consultas_envio_v1 WHERE ref=?",(ref,)).fetchone())
