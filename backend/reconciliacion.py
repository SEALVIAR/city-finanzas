"""Frontera de consulta City07 v0.2.0. Solo entorno de producción."""
import json
import re
from contextlib import closing
from city04.db import conectar, ErrorCity, canon
from city04.servicio import uid

IDENTIDAD = ("bot_id", "chat_id", "message_id", "update_id", "tipo_update")
ID = re.compile(r"[1-9][0-9]{0,19}")

def identidad(datos):
    if type(datos) is not dict or set(datos) != set(IDENTIDAD):
        raise ErrorCity("IDENTIDAD_INVALIDA")
    if any(type(datos[k]) is not str or not ID.fullmatch(datos[k]) for k in IDENTIDAD[:4]):
        raise ErrorCity("IDENTIDAD_INVALIDA")
    if datos["tipo_update"] not in ("message", "edited_message", "callback_query"):
        raise ErrorCity("TIPO_UPDATE_INVALIDO")
    return datos

def clave(datos):
    identidad(datos)
    if datos["tipo_update"]=="callback_query":
        return "tg:v1:"+uid("city07","telegram","callback-v1",datos["bot_id"],datos["chat_id"],datos["update_id"])
    return "tg:v1:" + uid("city07", "telegram", "v1", *(datos[k] for k in IDENTIDAD[:3]))

def coincide(origen, datos, ref):
    return (type(origen) is dict and origen.get("fuente") == "TELEGRAM"
            and origen.get("referencia") == ref and type(origen.get("contenido")) is dict
            and all(origen["contenido"].get(k) == datos[k] for k in IDENTIDAD))

def reconciliar(ruta, datos, *, entrada=None):
    """Una sola instantánea RO; nunca escribe ni devuelve el contenido original."""
    identidad(datos)
    ref = clave(datos)
    def salida(estado, resultado_ref=None, n=None):
        return {"entorno":"ENSAYO_INTEGRACION", "estado":estado, "resultado_ref":resultado_ref, "movimientos":n}
    if datos["tipo_update"] != "message":
        return salida("REVISION_EDICION")
    with closing(conectar(ruta, lectura=True)) as c:
        c.execute("BEGIN")
        plan_exacto = None
        if entrada is not None:
            from registro import VERSIONES_COMPATIBLES, interpretar
            from entorno_prod import verificar_base
            verificar_base(c)
            # Un pendiente durable se compara antes de interpretar su contenido.
            pendiente = c.execute("SELECT * FROM v_pendientes_operativos WHERE clave=?", (ref,)).fetchone()
            if pendiente is not None:
                from aclaraciones import coincidente
                return coincidente(c, pendiente, entrada, datos, ref) or salida("CONFLICTO")
            plan = c.execute("SELECT entrada_json,payload_json,interprete FROM propuestas_city07_v1 WHERE clave=?", (ref,)).fetchone()
            if plan is not None:
                if plan["entrada_json"] != canon(entrada) or plan["interprete"] not in VERSIONES_COMPATIBLES:
                    return salida("CONFLICTO")
                plan_exacto = json.loads(plan["payload_json"])
                origen_esperado = {"fuente":"TELEGRAM","referencia":ref,"contenido":{
                    **datos,"sender_id":entrada["sender_id"],"texto_original":json.loads(entrada["texto_original_json"]),
                    "fecha_mensaje_utc":entrada["fecha_mensaje_utc"],"fecha_recepcion_utc":entrada["fecha_recepcion_utc"]}}
                if plan_exacto.get("origen") != origen_esperado:
                    return salida("CONFLICTO")
            else:
                # Valida el formato admitido sin persistir ni registrar nada.
                interpretar(entrada, datos)
        s = c.execute("SELECT payload_json, resultado_json FROM solicitudes_escritura WHERE clave=?", (ref,)).fetchone()
        p = c.execute("SELECT origen_json, estado_actual FROM v_pendientes_operativos WHERE clave=?", (ref,)).fetchone()
        if s is not None:
            if p is not None:
                return salida("CONFLICTO")
            payload, res = map(json.loads, s)
            if entrada is not None:
                if plan_exacto is None or payload != {
                    "accion":"registrar", **plan_exacto, "nuevas_obligaciones":[],
                    "pendiente_clave":None,"evidencia_aclaracion":None
                }:
                    return salida("CONFLICTO")
            if payload.get("accion") != "registrar" or not coincide(payload.get("origen"), datos, ref):
                return salida("CONFLICTO")
            ids = res.get("movimientos")
            if res.get("estado") != "CONTABILIZADO" or not isinstance(ids, list) or not ids or len(ids) != len(set(ids)):
                return salida("CONFLICTO")
            ops = payload.get("operaciones")
            if not isinstance(ops,list) or not ops or any(type(op) is not dict or type(op.get("item")) is not str for op in ops):
                return salida("CONFLICTO")
            oid=uid("origen","TELEGRAM",ref)
            esperados=[uid("movimiento",oid,op["item"]) for op in ops]
            if ids!=esperados:
                return salida("CONFLICTO")
            movimientos = c.execute("SELECT id, estado FROM movimientos WHERE solicitud_clave=?", (ref,)).fetchall()
            if {r["id"] for r in movimientos} != set(ids) or any(r["estado"] != "CONTABILIZADO" for r in movimientos):
                return salida("CONFLICTO")
            return salida("CONTABILIZADO", ref, len(ids))
        if p is not None:
            if entrada is not None: return salida("CONFLICTO")
            if p["estado_actual"] != "PENDIENTE" or not coincide(json.loads(p["origen_json"]), datos, ref):
                return salida("CONFLICTO")
            return salida("REQUIERE_ACLARACION", ref, 0)
        # Un origen con el namespace previsto pero sin resultado por clave no es ausencia segura.
        if c.execute("SELECT 1 FROM registros_origen WHERE fuente='TELEGRAM' AND referencia_origen=?", (ref,)).fetchone():
            return salida("CONFLICTO")
        plan=c.execute("SELECT entrada_json,payload_json FROM propuestas_city07_v1 WHERE clave=?", (ref,)).fetchone()
        if plan is not None:
            entrada=json.loads(plan["entrada_json"])
            payload=json.loads(plan["payload_json"])
            if not all(entrada.get(k)==datos[k] for k in IDENTIDAD) or not coincide(payload.get("origen"),datos,ref):
                return salida("CONFLICTO")
            return salida("PROPUESTA_PERSISTIDA",ref,0)
        # Solo ausencia en esta base de producción/namespace; no demuestra ausencia en otras bases.
        return salida("SIN_RESULTADO", None, 0)

def reconciliar_exacto(ruta, entrada):
    """Consulta de producción: compara los nueve campos con el plan durable, en una instantánea RO."""
    from registro import validar_entrada
    ids = validar_entrada(entrada)
    return reconciliar(ruta, ids, entrada=entrada)
