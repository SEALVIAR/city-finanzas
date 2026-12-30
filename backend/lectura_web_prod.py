"""Proyección City08, en la misma ruta de SQLite que el escritor City07.
No usa captura, lateral, escritor ni inicialización. Una transacción por respuesta.
"""
from contextlib import closing, contextmanager
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
import sqlite3
from time import monotonic

from city04.db import conectar, ErrorCity
from city04 import consultas
from entorno_prod import verificar_base, PERFIL
from lectura08 import validar, resultado, BaseNoDisponible
from contrato08 import VERSION, INTEGRACION, PRODUCCION

BOGOTA = timezone(timedelta(hours=-5))
FECHA_INTEGRACION = PERFIL.fecha_economica
# Ambos modos sólo son alcanzables desde el adaptador HTTP, nunca por parámetros del cliente.
MODOS = (INTEGRACION,)


@contextmanager
def lectura_web(ruta, entorno):
    p = Path(ruta)
    try:
        if entorno not in MODOS or not p.is_file() or p.is_symlink() or p.parent.is_symlink():
            raise BaseNoDisponible("BASE_WEB_NO_DISPONIBLE")
        with closing(conectar(p, lectura=True)) as c:
            # Cota de espera por bloqueos; una consulta web no debe monopolizar al escritor.
            c.execute("PRAGMA busy_timeout=2000")
            limite=monotonic()+4.0
            c.set_progress_handler(lambda: int(monotonic()>limite), 1000)
            c.execute("BEGIN")
            if c.execute("PRAGMA query_only").fetchone()[0] != 1 or c.execute("PRAGMA user_version").fetchone()[0] != 3:
                raise BaseNoDisponible("BASE_WEB_NO_DISPONIBLE")
            verificar_base(c)
            yield c
    except (sqlite3.Error, OSError, ErrorCity, TypeError, KeyError, IndexError):
        raise BaseNoDisponible("BASE_WEB_NO_DISPONIBLE") from None


def fecha_economica(entorno):
    if entorno != INTEGRACION:raise BaseNoDisponible("BASE_WEB_NO_DISPONIBLE")
    return FECHA_INTEGRACION


def metadatos(c, entorno):
    return {"entorno": entorno, "solo_lectura": True, "version_contrato": VERSION,
            "corte": consultas.corte(c), "fecha_economica": fecha_economica(entorno)}


def salud_web(ruta, entorno):
    with lectura_web(ruta, entorno) as c:
        return {"estado": "OK", **metadatos(c, entorno)}


def ejecutar_web(ruta, entorno, pedido, key):
    nombre, p = validar(pedido)
    # No se consultan supuestas fechas económicas futuras en este perfil.
    hoy = fecha_economica(entorno)
    from contrato08 import SolicitudInvalida
    if any(p[k] > hoy for k in ("desde", "hasta", "fecha_saldo") if k in p):
        raise SolicitudInvalida("SOLICITUD_INVALIDA")
    with lectura_web(ruta, entorno) as c:
        return {**metadatos(c, entorno), "moneda": "COP", "consulta": nombre,
                "consultado_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "resultado": resultado(c, nombre, p, key)}
