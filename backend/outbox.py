"""Bandeja durable de confirmaciones; solo ensayo, sin tokens ni destinatarios."""
from contextlib import closing
from datetime import datetime, timezone, timedelta
import json
import re
import secrets
from city04.db import conectar, transaccion, canon, ErrorCity
from reconciliacion import identidad, reconciliar
from registro import Conflicto, BOT_DEMO, CHAT_DEMO, MAX_MOVIMIENTOS, identidad_admitida

TABLA = "confirmaciones_city07_v1"
TABLA_AVISOS = "avisos_aclaracion_city07_v1"

def _tabla_validada(tabla):
    if tabla not in (TABLA,TABLA_AVISOS): raise RuntimeError("TABLA_NO_AUTORIZADA")
    return tabla
MAX_INTENTOS = 5
LEASE_SEGUNDOS = 120
REF = re.compile(r"tg:v1:[0-9a-f]{64}")
TOKEN = re.compile(r"[0-9a-f]{32}")
ID = re.compile(r"[1-9][0-9]{0,19}")

def utc(t=None):
    return (t or datetime.now(timezone.utc)).isoformat(timespec="milliseconds").replace("+00:00", "Z")

def inicializar(c):
    with transaccion(c):
        c.execute("""CREATE TABLE IF NOT EXISTS confirmaciones_city07_v1 (
          resultado_ref TEXT PRIMARY KEY REFERENCES solicitudes_escritura(clave),
          mensaje TEXT NOT NULL, estado TEXT NOT NULL CHECK(estado IN
            ('PENDIENTE','ENVIANDO','ENVIADA','ERROR_REINTENTABLE','ERROR_FINAL','INCIERTA')),
          intentos INTEGER NOT NULL DEFAULT 0 CHECK(intentos BETWEEN 0 AND 5),
          creada_utc TEXT NOT NULL, actualizada_utc TEXT NOT NULL,
          lease_id TEXT UNIQUE, lease_hasta_utc TEXT, proximo_intento_utc TEXT,
          telegram_message_id TEXT, error_codigo TEXT,
          ultimo_resultado_json TEXT CHECK(ultimo_resultado_json IS NULL OR json_valid(ultimo_resultado_json))
        ) STRICT""")
        c.execute("""CREATE INDEX IF NOT EXISTS confirmaciones_city07_estado
          ON confirmaciones_city07_v1(estado, proximo_intento_utc, creada_utc)""")

def campos(d,k):
    if type(d) is not dict or set(d)!=set(k):
        raise ErrorCity("CAMPOS_INVALIDOS")

def referencia(v):
    if type(v) is not str or not REF.fullmatch(v):
        raise ErrorCity("REFERENCIA_INVALIDA")
    return v

def fila(c, ref, tabla=TABLA):
    tabla=_tabla_validada(tabla)
    r=c.execute(f"SELECT * FROM {tabla} WHERE resultado_ref=?",(ref,)).fetchone()
    if r is None: raise ErrorCity("CONFIRMACION_INEXISTENTE")
    return dict(r)

def salida(r, *, envio=False):
    s={"entorno":"ENSAYO_INTEGRACION","resultado_ref":r["resultado_ref"],"estado":r["estado"],
       "intentos":r["intentos"],"proximo_intento_utc":r["proximo_intento_utc"],
       "telegram_message_id":r["telegram_message_id"],"error_codigo":r["error_codigo"]}
    if "plantilla" in r: s.update(tipo="AVISO_ACLARACION",plantilla=r["plantilla"],mensaje=r["mensaje"])
    if envio: s.update(mensaje=r["mensaje"],lease_id=r["lease_id"],lease_hasta_utc=r["lease_hasta_utc"])
    return s

def encolar(ruta,d):
    identidad(d)
    if not identidad_admitida(d,d["chat_id"]) or d["tipo_update"]!="message":
        raise ErrorCity("IDENTIDAD_NO_AUTORIZADA")
    r=reconciliar(ruta,d)
    if r["estado"]!="CONTABILIZADO" or type(r["movimientos"]) is not int or not 1<=r["movimientos"]<=MAX_MOVIMIENTOS:
        raise ErrorCity("CONTABILIZACION_NO_CONFIRMADA")
    with closing(conectar(ruta)) as c, transaccion(c):
        return encolar_resultado(c,r)

def encolar_resultado(c,r):
    if not c.in_transaction or type(r["movimientos"]) is not int or not 1<=r["movimientos"]<=MAX_MOVIMIENTOS:
        raise ErrorCity("CONTABILIZACION_NO_CONFIRMADA")
    ref=referencia(r["resultado_ref"])
    frase="Movimiento contabilizado correctamente." if r["movimientos"]==1 else "Movimientos contabilizados correctamente."
    mensaje=("✅ City — Confirmación financiera\n\nEntorno: ENSAYO_INTEGRACION\n"
             f"{frase}\n"
             f"Movimientos registrados: {r['movimientos']}\n\nReferencia: {ref}\n\n"
             "Registro en tu libro financiero; City no mueve dinero.")
    t=utc()
    c.execute("""INSERT INTO confirmaciones_city07_v1
      (resultado_ref,mensaje,estado,creada_utc,actualizada_utc)
      VALUES(?,?,'PENDIENTE',?,?) ON CONFLICT(resultado_ref) DO NOTHING""",(ref,mensaje,t,t))
    return salida(fila(c,ref))

def estado(ruta,d):
    campos(d,["resultado_ref"])
    ref=referencia(d["resultado_ref"])
    with closing(conectar(ruta,lectura=True)) as c:
        return salida(fila(c,ref))

def reclamar(ruta,d, *, reloj=None, _tabla=TABLA, _guardia=None, _ref=None):
    tabla=_tabla_validada(_tabla)
    campos(d,[])
    destino = referencia(_ref) if _ref is not None else None
    filtro_ref = " AND resultado_ref=?" if destino is not None else ""
    argumentos = (destino,) if destino is not None else ()
    t=reloj or datetime.now(timezone.utc)
    ahora=utc(t)
    with closing(conectar(ruta)) as c, transaccion(c):
        if _guardia is not None: _guardia(c)
        # No sabemos si Telegram recibió un envío cuyo lease expiró.
        # Conservar lease/ticket para admitir una respuesta tardía verificable.
        c.execute(f"""UPDATE {tabla}
          SET estado='INCIERTA',error_codigo='LEASE_EXPIRADO',actualizada_utc=?
          WHERE estado='ENVIANDO' AND lease_hasta_utc<=?{filtro_ref}""",(ahora,ahora,*argumentos))
        filtro=(" AND EXISTS (SELECT 1 FROM v_pendientes_operativos p WHERE p.clave=resultado_ref AND p.estado_actual='PENDIENTE')"
                if tabla==TABLA_AVISOS else "")
        r=c.execute(f"""SELECT resultado_ref FROM {tabla}
          WHERE intentos<? AND (estado='PENDIENTE' OR
             (estado='ERROR_REINTENTABLE' AND proximo_intento_utc<=?)){filtro}{filtro_ref}
          ORDER BY creada_utc,resultado_ref LIMIT 1""",(MAX_INTENTOS,ahora,*argumentos)).fetchone()
        if r is None:
            res={"entorno":"ENSAYO_INTEGRACION","estado":"SIN_PENDIENTES"}
            if tabla==TABLA_AVISOS: res["tipo"]="AVISO_ACLARACION"
            return res
        ref=r["resultado_ref"]
        lease=secrets.token_hex(16)
        c.execute(f"""UPDATE {tabla} SET estado='ENVIANDO',
          intentos=intentos+1,lease_id=?,lease_hasta_utc=?,actualizada_utc=?,
          proximo_intento_utc=NULL,error_codigo=NULL,ultimo_resultado_json=NULL
          WHERE resultado_ref=?""",
          (lease,utc(t+timedelta(seconds=LEASE_SEGUNDOS)),ahora,ref))
        return salida(fila(c,ref,tabla),envio=True)

def marcar(ruta,d, *, reloj=None, _tabla=TABLA, _guardia=None):
    tabla=_tabla_validada(_tabla)
    if type(d) is not dict: raise ErrorCity("CAMPOS_INVALIDOS")
    tipo=d.get("tipo")
    extras={"ENVIADA":["telegram_message_id"],"RECHAZO_429":["retry_after"],"INCIERTA":[],"RECHAZO_FINAL":[]}
    if type(tipo) is not str or tipo not in extras: raise ErrorCity("RESULTADO_INVALIDO")
    campos(d,["resultado_ref","lease_id","tipo"]+extras[tipo])
    ref=referencia(d["resultado_ref"])
    lease=d["lease_id"]
    if type(lease) is not str or not TOKEN.fullmatch(lease): raise ErrorCity("LEASE_INVALIDO")
    mid=d.get("telegram_message_id")
    retry=d.get("retry_after")
    if tipo=="ENVIADA" and (type(mid) is not str or not ID.fullmatch(mid)): raise ErrorCity("MENSAJE_INVALIDO")
    if tipo=="RECHAZO_429" and (type(retry) is not int or not 1<=retry<=86400): raise ErrorCity("RETRY_AFTER_INVALIDO")
    t=reloj or datetime.now(timezone.utc)
    with closing(conectar(ruta)) as c, transaccion(c):
        if _guardia is not None: _guardia(c)
        r=fila(c,ref,tabla)
        if r["lease_id"]!=lease: raise Conflicto("LEASE_NO_COINCIDE")
        anterior=r["ultimo_resultado_json"]
        cuerpo=canon(d)
        if anterior==cuerpo: return salida(r)
        # Una entrega incierta permite cerrar con evidencia tardía del mismo intento.
        if r["estado"] not in ("ENVIANDO","INCIERTA") or (anterior and r["estado"]!="INCIERTA"):
            raise Conflicto("RESULTADO_NO_COMPATIBLE")
        if tipo=="ENVIADA" and tabla==TABLA_AVISOS and c.execute(
            f"SELECT 1 FROM {tabla} WHERE telegram_message_id=? AND resultado_ref<>?",(mid,ref)).fetchone():
            raise Conflicto("RECIBO_YA_ASOCIADO")
        siguiente=None; error=None
        if tipo=="ENVIADA": nuevo="ENVIADA"
        elif tipo=="INCIERTA": nuevo="INCIERTA"; error="ENVIO_NO_CONFIRMADO"
        elif tipo=="RECHAZO_FINAL": nuevo="ERROR_FINAL"; error="RECHAZO_CONFIRMADO"
        else:
            error="TELEGRAM_429"
            nuevo="ERROR_FINAL" if r["intentos"]>=MAX_INTENTOS else "ERROR_REINTENTABLE"
            if nuevo=="ERROR_REINTENTABLE":
                demora=max(retry,min(3600,60*2**(r["intentos"]-1)))
                siguiente=utc(t+timedelta(seconds=demora))
        c.execute(f"""UPDATE {tabla}
          SET estado=?,actualizada_utc=?,proximo_intento_utc=?,telegram_message_id=?,
              error_codigo=?,ultimo_resultado_json=?
          WHERE resultado_ref=?""",(nuevo,utc(t),siguiente,mid,error,cuerpo,ref))
        return salida(fila(c,ref,tabla))
