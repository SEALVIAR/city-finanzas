"""Correlación estricta de respuestas de producción. Solo lectura."""
from contextlib import closing
import json,re
from city04.db import conectar, ErrorCity
from registro import validar_entrada, instante, interpretar, ErrorContenido, Conflicto, texto_operativo
from reconciliacion import clave
from aclaraciones import coincidente, colision, origen, VERSION
from avisos_aclaracion import _verificar_base

CABECERA=re.compile(r"ACLARAR ([1-9][0-9]{0,19})")
TIPOS={"GASTO","INGRESO","TRANSFERENCIA"}

class RevisionRespuesta(ErrorCity):
    def __init__(self,codigo,linea=None):
        super().__init__(codigo)
        self.codigo=codigo;self.linea=linea

def leer_texto(e):
    try: texto=json.loads(e["texto_original_json"])
    except (ValueError,TypeError) as exc: raise ErrorCity("TEXTO_JSON_INVALIDO") from exc
    if type(texto) is not str: raise ErrorCity("TEXTO_JSON_INVALIDO")
    return texto

def construir(c,e):
    """Plan candidato sobre la conexión del llamante; nunca persiste nada.

    El futuro resolver deberá ejecutar estas validaciones bajo control transaccional.
    """
    _verificar_base(c)
    ids=validar_entrada(e)
    ref_resp=clave(ids)
    t,recep=instante(e["fecha_mensaje_utc"]),instante(e["fecha_recepcion_utc"])
    if recep<t: raise ErrorCity("FECHAS_INCONSISTENTES")
    texto=leer_texto(e)
    cabecera,sep,cuerpo=texto.replace("\r\n","\n").partition("\n")
    m=CABECERA.fullmatch(cabecera)
    if m is None or not sep or not cuerpo.strip():
        raise RevisionRespuesta("FORMATO_RESPUESTA_INVALIDO")
    objetivo=m.group(1)
    if objetivo==ids["message_id"]:
        raise RevisionRespuesta("RESPUESTA_ES_MENSAJE_ORIGINAL")
    ref_pendiente=clave({**ids,"message_id":objetivo})
    if (colision(c,ref_resp) or
        c.execute("SELECT 1 FROM pendientes_operativos WHERE clave=?",(ref_resp,)).fetchone()):
        raise Conflicto("IDENTIDAD_RESPUESTA_YA_USADA")
    fila=c.execute("SELECT * FROM v_pendientes_operativos WHERE clave=?",(ref_pendiente,)).fetchone()
    if fila is None: raise RevisionRespuesta("PENDIENTE_NO_EXISTE")
    if fila["estado_actual"]!="PENDIENTE": raise RevisionRespuesta("PENDIENTE_YA_RESUELTO")
    p=json.loads(fila["propuesta_json"])
    if type(p) is not dict or p.get("version")!=VERSION or "entrada" not in p:
        raise RevisionRespuesta("PENDIENTE_NO_COMPATIBLE")
    anterior=p["entrada"]
    ids_original=validar_entrada(anterior)
    if (ids_original["message_id"]!=objetivo or clave(ids_original)!=ref_pendiente or
        ids_original["bot_id"]!=ids["bot_id"] or ids_original["chat_id"]!=ids["chat_id"] or
        anterior["sender_id"]!=e["sender_id"]):
        raise Conflicto("ORIGEN_INCOMPATIBLE")
    if not coincidente(c,fila,anterior,ids_original,ref_pendiente):
        raise Conflicto("PENDIENTE_INCOMPATIBLE")
    if ids["update_id"]==ids_original["update_id"]:
        raise Conflicto("UPDATE_RESPUESTA_REUTILIZADO")
    if t<instante(anterior["fecha_recepcion_utc"]):
        raise RevisionRespuesta("RESPUESTA_ANTERIOR_AL_ORIGEN")
    aviso=c.execute("SELECT estado,telegram_message_id FROM avisos_aclaracion_city07_v1 WHERE resultado_ref=?",(ref_pendiente,)).fetchone()
    if not aviso or aviso["estado"]!="ENVIADA" or not re.fullmatch(r"[1-9][0-9]{0,19}",aviso["telegram_message_id"] or ""):
        raise RevisionRespuesta("AVISO_NO_CONFIRMADO")
    # El mensaje corregido se interpreta con la fecha económica ORIGINAL.
    # El texto transformado no se usa como evidencia: se conserva respuesta exacta.
    virtual={**e,"texto_original_json":json.dumps(cuerpo,ensure_ascii=False),
             "fecha_mensaje_utc":anterior["fecha_mensaje_utc"],
             "fecha_recepcion_utc":anterior["fecha_recepcion_utc"]}
    try: ops=interpretar(virtual,ids)["operaciones"]
    except ErrorContenido as exc:
        raise RevisionRespuesta(exc.codigo,exc.linea) from exc
    # Si el original parece un lote estructurado, no permitir perder líneas.
    # No se infiere una cantidad de movimientos de texto libre.
    anteriores=[x for x in texto_operativo(leer_texto(anterior)).replace("\r\n","\n").split("\n") if x.strip()]
    if anteriores and all(x.split("|",1)[0].strip() in TIPOS and "|" in x for x in anteriores):
        if len(anteriores)>10: raise RevisionRespuesta("LOTE_ORIGINAL_SUPERA_LIMITE")
        if len(anteriores)!=len(ops): raise RevisionRespuesta("NUMERO_MOVIMIENTOS_NO_COINCIDE")
    return {"pendiente_ref":ref_pendiente,"respuesta_ref":ref_resp,
            "entrada_original":anterior,"entrada_respuesta":e,
            "origen":json.loads(fila["origen_json"]),
            "evidencia_aclaracion":origen(e,ids,ref_resp),"operaciones":ops}

def prevalidar_respuesta(ruta,e):
    # La reconciliación de dev.4c.2 detecta planes y commits previos.
    from resolucion import reconciliar_respuesta
    return reconciliar_respuesta(ruta,e)
