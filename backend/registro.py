"""Registro determinista de producción; mantén el motor City04 sin cambios."""
from datetime import datetime, timezone, timedelta
from contextlib import closing
from contextvars import ContextVar
import json
import re
from city04.db import conectar, transaccion, canon, ahora, ErrorCity
from city04 import servicio
from reconciliacion import IDENTIDAD, identidad, clave, reconciliar_exacto

VERSION = "lote-estricto-v3"
VERSIONES_COMPATIBLES = frozenset({"gasto-estricto-v1", "movimiento-estricto-v2", VERSION})
MAX_MOVIMIENTOS = 10
CAMPOS = set(IDENTIDAD) | {"sender_id", "texto_original_json", "fecha_mensaje_utc", "fecha_recepcion_utc"}
BOT_DEMO = "900000001"
CHAT_DEMO = "900000002"
# Solo el nuevo servicio de captura activa este contexto por solicitud.
# Los endpoints legados siguen restringidos a identidades sintéticas.
CAPTURA_AUTORIZADA = ContextVar("captura_autorizada", default=None)

def identidad_admitida(ids, sender):
    if CAPTURA_AUTORIZADA.get() is None:
        return False
    bot, chat = CAPTURA_AUTORIZADA.get()
    return (ids["bot_id"], ids["chat_id"], sender) == (bot, chat, chat)

def texto_operativo(texto):
    """Quita solo el prefijo explícito de producción; el origen conserva el texto exacto."""
    if CAPTURA_AUTORIZADA.get() is not None:
        return re.sub(r"^/registro(?:[ ]|\r?\n|$)", "", texto, count=1, flags=re.I)
    return texto

class Conflicto(ErrorCity):
    pass

class ErrorContenido(ErrorCity):
    """Entrada auténtica, pero texto no admitido por las reglas deterministas."""
    def __init__(self, codigo, linea=None):
        super().__init__(codigo)
        self.codigo = codigo
        self.linea = linea

def inicializar_adaptador(c):
    # Migración aditiva del adaptador, separada de las tres migraciones City04.
    with transaccion(c):
        c.execute("""CREATE TABLE IF NOT EXISTS propuestas_city07_v1 (
          clave TEXT PRIMARY KEY NOT NULL, entrada_json TEXT NOT NULL CHECK(json_valid(entrada_json)),
          payload_json TEXT NOT NULL CHECK(json_valid(payload_json)),
          interprete TEXT NOT NULL, creada_utc TEXT NOT NULL) STRICT""")
        c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS propuesta_resolucion_pendiente_unica
          ON propuestas_city07_v1(json_extract(payload_json,'$.pendiente_ref'))
          WHERE interprete='respuesta-estricta-v1'""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS propuestas_city07_no_update
                     BEFORE UPDATE ON propuestas_city07_v1
                     BEGIN SELECT RAISE(ABORT,'Propuesta inmutable'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS propuestas_city07_no_delete
                     BEFORE DELETE ON propuestas_city07_v1
                     BEGIN SELECT RAISE(ABORT,'Propuesta inmutable'); END""")

def instante(s):
    if type(s) is not str or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z",s):
        raise ErrorCity("FECHA_INVALIDA")
    try:
        return datetime.fromisoformat(s.replace("Z","+00:00"))
    except ValueError as e:
        raise ErrorCity("FECHA_INVALIDA") from e

def validar_entrada(datos, *, callback=False):
    if type(datos) is not dict or set(datos) != CAMPOS:
        raise ErrorCity("CAMPOS_INVALIDOS")
    ids = identidad({k:datos[k] for k in IDENTIDAD})
    if ids["tipo_update"] != "message" and not (callback and ids["tipo_update"]=="callback_query"):
        raise ErrorCity("EDICION_REQUIERE_REVISION")
    # Por defecto solo identidades demo; el consumidor privado necesita contexto autorizado.
    if not identidad_admitida(ids, datos["sender_id"]):
        raise ErrorCity("IDENTIDAD_NO_AUTORIZADA")
    if type(datos["texto_original_json"]) is not str or len(datos["texto_original_json"]) > 1500:
        raise ErrorCity("TEXTO_INVALIDO")
    if ids["tipo_update"]=="callback_query":
        from interaccion11 import comando
        comando(datos)
        if datos["fecha_mensaje_utc"]!=datos["fecha_recepcion_utc"]:raise ErrorCity("CALLBACK_FECHA_INVALIDA")
    return ids

def interpretar(datos, ids):
    t = instante(datos["fecha_mensaje_utc"])
    recep = instante(datos["fecha_recepcion_utc"])
    if recep < t:
        raise ErrorCity("FECHAS_INCONSISTENTES")
    fecha_op=t.astimezone(timezone(timedelta(hours=-5))).date().isoformat()
    from entorno_prod import PERFIL
    if fecha_op <= PERFIL.corte:
        raise ErrorCity("FECHA_ANTERIOR_AL_INICIO_OPERATIVO")
    try:
        texto=json.loads(datos["texto_original_json"])
    except (ValueError,TypeError) as e:
        raise ErrorCity("TEXTO_JSON_INVALIDO") from e
    if type(texto) is not str:
        raise ErrorCity("TEXTO_JSON_INVALIDO")
    operativo=texto_operativo(texto)
    if not 1<=len(operativo)<=500:
        raise ErrorContenido("LONGITUD_TEXTO_NO_ADMITIDA")
    # Admitir LF y CRLF como separadores, conservando el original exacto en el plan.
    lineas=operativo.replace("\r\n","\n").split("\n")
    if not 1<=len(lineas)<=MAX_MOVIMIENTOS:
        raise ErrorContenido("NUMERO_LINEAS_NO_ADMITIDO")
    for i, linea in enumerate(lineas, 1):
        if not linea.strip() or any(ord(c)<32 for c in linea):
            raise ErrorContenido("LINEA_INVALIDA", i)
    operaciones=[interpretar_linea(linea,fecha_op,i) for i,linea in enumerate(lineas,1)]
    ref=clave(ids)
    origen={"fuente":"TELEGRAM","referencia":ref,"contenido":{
        **ids,"sender_id":datos["sender_id"],"texto_original":texto,
        "fecha_mensaje_utc":datos["fecha_mensaje_utc"],"fecha_recepcion_utc":datos["fecha_recepcion_utc"]
    }}
    return {"origen":origen,"operaciones":operaciones}

def interpretar_linea(linea, fecha_op, item):
    campos=[s.strip() for s in linea.split("|")]
    tipo=campos[0]
    from entorno_prod import DISP
    cuentas=DISP
    if tipo in ("GASTO","INGRESO"):
        if len(campos)!=4:
            raise ErrorContenido("FORMATO_NO_ADMITIDO", item)
        if campos[2] not in cuentas:
            raise ErrorContenido("CUENTA_NO_ADMITIDA", item)
        efectos={"origen" if tipo=="GASTO" else "destino":campos[2]}
    elif tipo=="TRANSFERENCIA":
        if len(campos)!=5:
            raise ErrorContenido("FORMATO_NO_ADMITIDO", item)
        if campos[2] not in cuentas or campos[3] not in cuentas:
            raise ErrorContenido("CUENTA_NO_ADMITIDA", item)
        if campos[2]==campos[3]:
            raise ErrorContenido("TRANSFERENCIA_INVALIDA", item)
        efectos={"origen":campos[2],"destino":campos[3]}
    else:
        raise ErrorContenido("FORMATO_NO_ADMITIDO", item)
    descripcion=campos[-1]
    if not 1<=len(descripcion)<=200:
        raise ErrorContenido("DESCRIPCION_INVALIDA", item)
    try:
        importe=servicio.centavos(campos[1])
    except ErrorCity as exc:
        raise ErrorContenido("IMPORTE_INVALIDO", item) from exc
    if importe<=0:
        raise ErrorContenido("IMPORTE_INVALIDO", item)
    return {"item":str(item),"tipo":tipo,"fecha":fecha_op,"descripcion":descripcion,"importe_centavos":importe,**efectos}

def preparar(ruta, datos):
    """Persiste antes de la escritura financiera. Mismo mensaje/payload reutiliza exactamente el plan."""
    ids=validar_entrada(datos)
    ref=clave(ids)
    entrada=canon(datos)
    with closing(conectar(ruta)) as c, transaccion(c):
        from entorno_prod import verificar_base
        verificar_base(c)
        r=c.execute("SELECT entrada_json,payload_json,interprete FROM propuestas_city07_v1 WHERE clave=?",(ref,)).fetchone()
        if r:
            if r["entrada_json"]!=entrada or r["interprete"] not in VERSIONES_COMPATIBLES:
                raise Conflicto("CONFLICTO_PAYLOAD")
            return ref,json.loads(r["payload_json"]),ids
        if (c.execute("SELECT 1 FROM solicitudes_escritura WHERE clave=?",(ref,)).fetchone() or
            c.execute("SELECT 1 FROM pendientes_operativos WHERE clave=?",(ref,)).fetchone() or
            c.execute("SELECT 1 FROM registros_origen WHERE fuente='TELEGRAM' AND referencia_origen=?",(ref,)).fetchone()):
            raise Conflicto("ORIGEN_YA_EXISTENTE")
        payload=interpretar(datos,ids)
        c.execute("INSERT INTO propuestas_city07_v1 VALUES(?,?,?,?,?)",(ref,entrada,canon(payload),VERSION,ahora()))
        return ref,payload,ids

def registrar(ruta, datos):
    ref,payload,ids=preparar(ruta,datos)
    # A partir de aquí el plan es durable. La transacción City04 garantiza todo o nada.
    with closing(conectar(ruta)) as c:
        resultado=servicio.registrar(c,ref,**payload)
    # Solo se responde éxito después de verificar el resultado durable.
    resultado_durable=reconciliar_exacto(ruta,datos)
    if resultado.get("estado")!="CONTABILIZADO" or resultado_durable["estado"]!="CONTABILIZADO" or resultado_durable["movimientos"]!=len(payload["operaciones"]):
        raise RuntimeError("RESULTADO_NO_VERIFICADO")
    return resultado_durable
