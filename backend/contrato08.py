"""Constantes de transporte compartidas sin dependencia de servidor o SQLite."""
import re

VERSION = "0.1"
ENTORNO = "ENSAYO_SINTETICO"
INTEGRACION = "ENSAYO_INTEGRACION"
PRODUCCION = "PRODUCCION"
RUTA_WEB_SALUD = "/v1/web/health"
HEADER_WEB = "X-City-Web-Token"
RUTA_CONSULTA = "/v1/web/consultas/ejecutar"
RUTA_SALUD = "/health"
MAX_BYTES = 8192
HOST = "127.0.0.1"

def validar_token(token):
    if type(token) is not str or not re.fullmatch("[0-9a-f]{64}",token):
        raise ValueError("TOKEN_ENSAYO_INVALIDO")
    return token

class SolicitudInvalida(ValueError):
    pass

class CursorObsoleto(ValueError):
    pass
