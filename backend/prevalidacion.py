"""Prevalidación de producción, solo lectura: nunca guarda ni envía."""
from registro import ErrorContenido, validar_entrada
from reconciliacion import reconciliar_exacto, reconciliar

def prevalidar(ruta, entrada):
    ids = validar_entrada(entrada)
    try:
        return reconciliar_exacto(ruta, entrada)
    except ErrorContenido as exc:
        # Una identidad ya usada nunca se puede reclasificar por texto nuevo.
        # Dos lecturas conservadoras; el futuro guardado debe revalidar bajo transacción.
        existente = reconciliar(ruta, ids)
        if existente["estado"] != "SIN_RESULTADO":
            return {"entorno":"ENSAYO_INTEGRACION", "estado":"CONFLICTO",
                    "resultado_ref":None, "movimientos":0}
        # Es una propuesta de revisión, no un pendiente guardado.
        return {"entorno":"ENSAYO_INTEGRACION", "estado":"ACLARACION_NECESARIA",
                "resultado_ref":None, "movimientos":0,
                "codigo":exc.codigo, "linea":exc.linea}
