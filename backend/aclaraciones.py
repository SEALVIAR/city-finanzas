"""Pendientes durables de City07; nunca crea asientos ni confirmaciones financieras."""
import json
from contextlib import closing
from city04.db import conectar, transaccion, canon, ahora, ErrorCity
from reconciliacion import clave, reconciliar_exacto
from registro import validar_entrada, interpretar, ErrorContenido, Conflicto

VERSION = "aclaracion-estricta-v1"
CODIGOS_LINEA = {"FORMATO_NO_ADMITIDO","CUENTA_NO_ADMITIDA",
    "TRANSFERENCIA_INVALIDA","DESCRIPCION_INVALIDA","IMPORTE_INVALIDO","LINEA_INVALIDA"}
CODIGOS_LOTE = {"LONGITUD_TEXTO_NO_ADMITIDA","NUMERO_LINEAS_NO_ADMITIDO"}

def origen(entrada, ids, ref):
    return {"fuente":"TELEGRAM","referencia":ref,"contenido":{
        **ids,"sender_id":entrada["sender_id"],
        "texto_original":json.loads(entrada["texto_original_json"]),
        "fecha_mensaje_utc":entrada["fecha_mensaje_utc"],
        "fecha_recepcion_utc":entrada["fecha_recepcion_utc"]}}

def colision(c, ref):
    return any(c.execute(q,(ref,)).fetchone() is not None for q in (
        "SELECT 1 FROM solicitudes_escritura WHERE clave=?",
        "SELECT 1 FROM propuestas_city07_v1 WHERE clave=?",
        "SELECT 1 FROM registros_origen WHERE fuente='TELEGRAM' AND referencia_origen=?",
        "SELECT 1 FROM movimientos WHERE solicitud_clave=?",
        "SELECT 1 FROM confirmaciones_city07_v1 WHERE resultado_ref=?"))

def coincidente(c, fila, entrada, ids, ref):
    """Comprueba evidencia inmutable, no vuelve a interpretar un pendiente."""
    if fila["estado_actual"]!="PENDIENTE" or colision(c,ref):
        return None
    p=json.loads(fila["propuesta_json"])
    if (type(p) is not dict or set(p)!={"version","entrada","codigo","linea"}
        or p["version"]!=VERSION or canon(p["entrada"])!=canon(entrada)):
        return None
    if fila["motivo"]!=p["codigo"] or fila["origen_json"]!=canon(origen(entrada,ids,ref)):
        return None
    codigo,linea=p["codigo"],p["linea"]
    if type(codigo) is not str or not (
        (codigo in CODIGOS_LINEA and type(linea) is int and 1<=linea<=10) or
        (codigo in CODIGOS_LOTE and linea is None)):
        return None
    return {"entorno":"ENSAYO_INTEGRACION","estado":"REQUIERE_ACLARACION",
            "resultado_ref":ref,"movimientos":0,"codigo":codigo,"linea":linea}

def guardar_aclaracion(ruta, entrada):
    ids=validar_entrada(entrada)
    ref=clave(ids)
    with closing(conectar(ruta)) as c, transaccion(c):
        from entorno_prod import verificar_base
        verificar_base(c)
        fila=c.execute("SELECT * FROM v_pendientes_operativos WHERE clave=?",(ref,)).fetchone()
        if fila is not None:
            esperado=coincidente(c,fila,entrada,ids,ref)
            if esperado is None:
                raise Conflicto("PENDIENTE_INCOMPATIBLE")
        else:
            if colision(c,ref):
                raise Conflicto("IDENTIDAD_YA_USADA")
            try:
                interpretar(entrada,ids)
            except ErrorContenido as exc:
                propuesta={"version":VERSION,"entrada":entrada,"codigo":exc.codigo,"linea":exc.linea}
                motivo=exc.codigo
            else:
                raise ErrorCity("CONTENIDO_VALIDO_NO_REQUIERE_ACLARACION")
            # Reutiliza tabla y triggers City04, sin llamar al servicio que abriría
            # una segunda transacción. Comprobación + INSERT son indivisibles.
            c.execute("""INSERT INTO pendientes_operativos
                       (clave,origen_json,propuesta_json,motivo,fecha_registro_utc,estado)
                       VALUES (?,?,?,?,?,'PENDIENTE')""",
                      (ref,canon(origen(entrada,ids,ref)),canon(propuesta),motivo,ahora()))
            fila=c.execute("SELECT * FROM v_pendientes_operativos WHERE clave=?",(ref,)).fetchone()
            esperado=coincidente(c,fila,entrada,ids,ref)
            if esperado is None:
                raise RuntimeError("PENDIENTE_NO_VALIDADO")
        # Aviso no financiero y pendiente durable en la misma transacción.
        from avisos_aclaracion import _encolar_en_transaccion
        _encolar_en_transaccion(c,entrada,ids,ref)
    resultado=reconciliar_exacto(ruta,entrada)
    if resultado!=esperado:
        raise RuntimeError("ACLARACION_NO_CONFIRMADA")
    return resultado
