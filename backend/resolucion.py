"""Plan durable + resolución City04; restringido a ensayo."""
from contextlib import closing
import json
from city04.db import conectar,transaccion,canon,ahora
from city04.servicio import registrar as registrar_city04,uid
from registro import validar_entrada,Conflicto
from reconciliacion import clave
from respuestas import construir,RevisionRespuesta
from avisos_aclaracion import _verificar_base
from aclaraciones import coincidente

VERSION="respuesta-estricta-v1"

def _salida(p,estado,movimientos):
    return {"entorno":"ENSAYO_INTEGRACION","estado":estado,"pendiente_ref":p["pendiente_ref"],
            "respuesta_ref":p["respuesta_ref"],
            "resultado_ref":p["respuesta_ref"] if estado=="RESPUESTA_CONTABILIZADA" else None,
            "movimientos_propuestos":len(p["operaciones"]),
            "fecha_economica":p["operaciones"][0]["fecha"],"movimientos":movimientos}

def _revision(exc):
    return {"entorno":"ENSAYO_INTEGRACION","estado":"RESPUESTA_REQUIERE_REVISION","codigo":exc.codigo,"linea":exc.linea,"movimientos":0}

def _payload(p):
    return {"accion":"registrar","origen":p["origen"],"operaciones":p["operaciones"],
            "nuevas_obligaciones":[],"pendiente_clave":p["pendiente_ref"],
            "evidencia_aclaracion":p["evidencia_aclaracion"]}

def _plan_existente(c,e,ref):
    r=c.execute("SELECT * FROM propuestas_city07_v1 WHERE clave=?",(ref,)).fetchone()
    if not r:return None
    if r["interprete"]!=VERSION or r["entrada_json"]!=canon(e):
        raise Conflicto("IDENTIDAD_RESPUESTA_YA_USADA")
    p=json.loads(r["payload_json"])
    if p["respuesta_ref"]!=ref or canon(p["entrada_respuesta"])!=canon(e):
        raise RuntimeError("PLAN_RESPUESTA_INCONSISTENTE")
    return p

def _comprobar_target_reservado(c,p):
    r=c.execute("""SELECT clave FROM propuestas_city07_v1
        WHERE interprete=? AND json_extract(payload_json,'$.pendiente_ref')=?""",
        (VERSION,p["pendiente_ref"])).fetchone()
    if r and r["clave"]!=p["respuesta_ref"]:
        raise Conflicto("PENDIENTE_RESERVADO_POR_OTRA_RESPUESTA")

def _esperados(op):
    n=op["importe_centavos"]
    if op["tipo"]=="GASTO":return {op["origen"]:-n,"sys:gasto":n}
    if op["tipo"]=="INGRESO":return {op["destino"]:n,"sys:ingreso":-n}
    if op["tipo"]=="TRANSFERENCIA":return {op["origen"]:-n,op["destino"]:n}
    raise RuntimeError("TIPO_RESOLUCION_INCONSISTENTE")

def _verificar(c,p):
    """Verifica la instantánea durable, sin reinterpretar el plan."""
    ref,pend=p["respuesta_ref"],p["pendiente_ref"]
    fila=c.execute("SELECT * FROM v_pendientes_operativos WHERE clave=?",(pend,)).fetchone()
    if not fila or fila["origen_json"]!=canon(p["origen"]) or canon(json.loads(fila["propuesta_json"]).get("entrada"))!=canon(p["entrada_original"]):
        raise RuntimeError("PENDIENTE_ORIGINAL_INCONSISTENTE")
    s=c.execute("SELECT payload_json,resultado_json FROM solicitudes_escritura WHERE clave=?",(ref,)).fetchone()
    if not s:
        ids=validar_entrada(p["entrada_original"])
        if not coincidente(c,fila,p["entrada_original"],ids,pend):
            raise Conflicto("PENDIENTE_NO_DISPONIBLE")
        # Un commit parcial nunca debe parecer ausencia.
        if (c.execute("SELECT 1 FROM movimientos WHERE solicitud_clave=?",(ref,)).fetchone()
            or c.execute("SELECT 1 FROM registros_origen WHERE fuente='TELEGRAM' AND referencia_origen=?",(ref,)).fetchone()
            or c.execute("SELECT 1 FROM confirmaciones_city07_v1 WHERE resultado_ref=?",(ref,)).fetchone()):
            raise RuntimeError("RESOLUCION_PARCIAL")
        return _salida(p,"PLAN_RESOLUCION_PERSISTIDO",0)
    if s["payload_json"]!=canon(_payload(p)) or fila["estado_actual"]!="RESUELTO" or fila["solicitud_resolucion"]!=ref:
        raise RuntimeError("SOLICITUD_RESOLUCION_INCONSISTENTE")
    oid=uid("origen","TELEGRAM",pend);eid=uid("origen","TELEGRAM",ref)
    res=c.execute("SELECT solicitud_clave,evidencia_origen_id FROM resoluciones_pendientes WHERE clave_pendiente=?",(pend,)).fetchone()
    if not res or tuple(res)!=(ref,eid):raise RuntimeError("EVIDENCIA_RESOLUCION_INCONSISTENTE")
    for id_,o in ((oid,p["origen"]),(eid,p["evidencia_aclaracion"])):
        r=c.execute("SELECT fuente,referencia_origen,contenido_original,estado_revision FROM registros_origen WHERE id=?",(id_,)).fetchone()
        if not r or tuple(r)!=("TELEGRAM",o["referencia"],canon(o["contenido"]),"ACEPTADO"):
            raise RuntimeError("ORIGEN_RESOLUCION_INCONSISTENTE")
    ops=p["operaciones"];ids=[uid("movimiento",oid,op["item"]) for op in ops]
    resultado=json.loads(s["resultado_json"])
    if resultado!={"estado":"CONTABILIZADO","movimientos":ids} or len(ids)!=len(set(ids)):
        raise RuntimeError("RESULTADO_RESOLUCION_INCONSISTENTE")
    mov=c.execute("SELECT id,tipo,fecha,descripcion,estado FROM movimientos WHERE solicitud_clave=?",(ref,)).fetchall()
    if len(mov)!=len(ids) or {m["id"] for m in mov}!=set(ids):raise RuntimeError("MOVIMIENTOS_RESOLUCION_INCONSISTENTES")
    por_id={m["id"]:m for m in mov}
    for mid,op in zip(ids,ops):
        m=por_id[mid]
        if (m["tipo"],m["fecha"],m["descripcion"],m["estado"])!=(op["tipo"],op["fecha"],op["descripcion"],"CONTABILIZADO"):
            raise RuntimeError("DETALLE_RESOLUCION_INCONSISTENTE")
        vinc=c.execute("SELECT registro_origen_id,item,rol FROM movimiento_origen WHERE movimiento_id=?",(mid,)).fetchall()
        if len(vinc)!=2 or {tuple(v) for v in vinc}!={(oid,op["item"],"PRINCIPAL"),(eid,op["item"],"EVIDENCIA")}:
            raise RuntimeError("VINCULO_RESOLUCION_INCONSISTENTE")
        ef=c.execute("SELECT cuenta_id,importe_centavos FROM efectos WHERE movimiento_id=?",(mid,)).fetchall()
        if len(ef)!=2 or dict(ef)!=_esperados(op):raise RuntimeError("EFECTOS_RESOLUCION_INCONSISTENTES")
    return _salida(p,"RESPUESTA_CONTABILIZADA",len(ids))

def consultar(c,e):
    _verificar_base(c)
    ids=validar_entrada(e);ref=clave(ids)
    p=_plan_existente(c,e,ref)
    if p is not None:return _verificar(c,p)
    try:p=construir(c,e)
    except RevisionRespuesta as exc:return _revision(exc)
    _comprobar_target_reservado(c,p)
    # Igual contrato dev4c.1 para respuestas nuevas.
    return {"entorno":"ENSAYO_INTEGRACION","estado":"RESPUESTA_VALIDADA","pendiente_ref":p["pendiente_ref"],
            "respuesta_ref":ref,"movimientos_propuestos":len(p["operaciones"]),
            "fecha_economica":p["operaciones"][0]["fecha"],"movimientos":0}

def reconciliar_respuesta(ruta,e):
    with closing(conectar(ruta,lectura=True)) as c:
        c.execute("BEGIN")
        return consultar(c,e)

def preparar_resolucion(ruta,e):
    with closing(conectar(ruta)) as c,transaccion(c):
        _verificar_base(c)
        ref=clave(validar_entrada(e))
        p=_plan_existente(c,e,ref)
        if p is None:
            p=construir(c,e)
            _comprobar_target_reservado(c,p)
            c.execute("INSERT INTO propuestas_city07_v1 VALUES(?,?,?,?,?)",
                (ref,canon(e),canon(p),VERSION,ahora()))
        return p,_verificar(c,p)

def resolver(ruta,e):
    try:p,estado=preparar_resolucion(ruta,e)
    except RevisionRespuesta as exc:return _revision(exc)
    if estado["estado"]=="RESPUESTA_CONTABILIZADA":return estado
    # City04 abre su propia transacción y garantiza commit conjunto de lote,
    # registros de origen, evidencias y resolución. Plan previo inmutable.
    argumentos=_payload(p);argumentos.pop("accion")
    with closing(conectar(ruta)) as c:
        r=registrar_city04(c,p["respuesta_ref"],**argumentos)
    resultado=reconciliar_respuesta(ruta,e)
    if r["estado"]!="CONTABILIZADO" or resultado["estado"]!="RESPUESTA_CONTABILIZADA" or resultado["movimientos"]!=len(p["operaciones"]):
        raise RuntimeError("RESOLUCION_NO_CONFIRMADA")
    return resultado
