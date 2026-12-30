"""Frontera unificada de producción para movimientos y respuestas explícitas."""
import json,re
from contextlib import closing
from city04.db import conectar,transaccion,canon,ahora,ErrorCity
from registro import validar_entrada,Conflicto,registrar
from reconciliacion import clave,reconciliar_exacto
from prevalidacion import prevalidar
from aclaraciones import guardar_aclaracion
from avisos_aclaracion import _verificar_base
from respuestas import leer_texto
from resolucion import consultar,resolver
import outbox

REVISION="respuesta-revision-v1"
COMANDO=re.compile(r"^\s*/?aclarar\b",re.I)

def es_respuesta(e):
    validar_entrada(e)
    return bool(COMANDO.match(leer_texto(e)))

def _revision_existente(c,e):
    ref=clave(validar_entrada(e))
    r=c.execute("SELECT * FROM propuestas_city07_v1 WHERE clave=?",(ref,)).fetchone()
    if not r or r["interprete"]!=REVISION:return None
    if r["entrada_json"]!=canon(e):raise Conflicto("IDENTIDAD_RESPUESTA_YA_USADA")
    p=json.loads(r["payload_json"])
    if p["entrada"]!=e:raise RuntimeError("REVISION_INCONSISTENTE")
    # colision incluye el propio plan, así que verificar las otras tablas explícitamente.
    if any(c.execute(q,(ref,)).fetchone() for q in (
        "SELECT 1 FROM solicitudes_escritura WHERE clave=?",
        "SELECT 1 FROM registros_origen WHERE fuente='TELEGRAM' AND referencia_origen=?",
        "SELECT 1 FROM movimientos WHERE solicitud_clave=?",
        "SELECT 1 FROM pendientes_operativos WHERE clave=?",
        "SELECT 1 FROM confirmaciones_city07_v1 WHERE resultado_ref=?")):
        raise RuntimeError("REVISION_CONTABILIZADA_INCONSISTENTE")
    return {"entorno":"ENSAYO_INTEGRACION","estado":"RESPUESTA_RECHAZADA","resultado_ref":ref,
            "movimientos":0,"codigo":p["codigo"],"linea":p["linea"]}

def _traducir(r):
    estado=r["estado"]
    if estado=="RESPUESTA_REQUIERE_REVISION":
        return {"entorno":"ENSAYO_INTEGRACION","estado":"RESPUESTA_REVISION_NECESARIA","resultado_ref":None,
                "movimientos":0,"codigo":r["codigo"],"linea":r["linea"]}
    estados={"RESPUESTA_VALIDADA":"SIN_RESULTADO","PLAN_RESOLUCION_PERSISTIDO":"PROPUESTA_PERSISTIDA",
             "RESPUESTA_CONTABILIZADA":"CONTABILIZADO"}
    if estado not in estados:raise RuntimeError("RESPUESTA_ESTADO_DESCONOCIDO")
    return {"entorno":"ENSAYO_INTEGRACION","estado":estados[estado],
            "resultado_ref":None if estado=="RESPUESTA_VALIDADA" else r["respuesta_ref"],
            "movimientos":r["movimientos"],"clase":"RESPUESTA",
            "pendiente_ref":r["pendiente_ref"],"movimientos_propuestos":r["movimientos_propuestos"]}

def prevalidar_entrada(ruta,e):
    if not es_respuesta(e):return prevalidar(ruta,e)
    with closing(conectar(ruta,lectura=True)) as c:
        c.execute("BEGIN");_verificar_base(c)
        return _revision_existente(c,e) or _traducir(consultar(c,e))

def registrar_entrada(ruta,e):
    if not es_respuesta(e):return registrar(ruta,e)
    r=resolver(ruta,e)
    if r["estado"]!="RESPUESTA_CONTABILIZADA":raise ErrorCity("RESPUESTA_NO_CONTABILIZADA")
    return _traducir(r)

def guardar_revision(ruta,e):
    if not es_respuesta(e):return guardar_aclaracion(ruta,e)
    ref=clave(validar_entrada(e))
    with closing(conectar(ruta)) as c,transaccion(c):
        _verificar_base(c)
        anterior=_revision_existente(c,e)
        if anterior:return anterior
        r=consultar(c,e)
        if r["estado"]!="RESPUESTA_REQUIERE_REVISION":raise ErrorCity("RESPUESTA_NO_REQUIERE_REVISION")
        p={"entrada":e,"codigo":r["codigo"],"linea":r["linea"]}
        c.execute("INSERT INTO propuestas_city07_v1 VALUES(?,?,?,?,?)",(ref,canon(e),canon(p),REVISION,ahora()))
        esperado=_revision_existente(c,e)
        if esperado is None:raise RuntimeError("REVISION_NO_CONFIRMADA")
    return esperado

def confirmar_entrada(ruta,e):
    ids=validar_entrada(e)
    if not es_respuesta(e):
        r=reconciliar_exacto(ruta,e)
        if r["estado"]!="CONTABILIZADO":raise ErrorCity("CONTABILIZACION_NO_CONFIRMADA")
        return outbox.encolar(ruta,ids)
    # La confirmación solo se encola tras verificación exacta del commit de resolución.
    with closing(conectar(ruta)) as c,transaccion(c):
        _verificar_base(c)
        r=consultar(c,e)
        if r["estado"]!="RESPUESTA_CONTABILIZADA":raise ErrorCity("RESOLUCION_NO_CONFIRMADA")
        return outbox.encolar_resultado(c,{"resultado_ref":r["resultado_ref"],"movimientos":r["movimientos"]})
