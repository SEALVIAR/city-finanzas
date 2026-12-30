"""Adaptador de transporte web RO. Credencial separada, sin usar rutas de City07."""
import hmac
import json
import re
from threading import BoundedSemaphore
from contrato08 import (HEADER_WEB, RUTA_WEB_SALUD, RUTA_CONSULTA, MAX_BYTES,
                         validar_token, SolicitudInvalida, CursorObsoleto,
                         PRODUCCION, INTEGRACION)
from lectura08 import BaseNoDisponible
from lectura_web_prod import salud_web, ejecutar_web


class PeticionHTTP(ValueError):
    def __init__(self, status, codigo):
        self.status, self.codigo = status, codigo


def sin_duplicados(pares):
    d = dict(pares)
    if len(d) != len(pares):
        raise ValueError("JSON_INVALIDO")
    return d


def no_constante(_):
    raise ValueError("JSON_INVALIDO")


def cuerpo(h):
    if any(h.headers.get_all(k, []) for k in ("Transfer-Encoding", "Content-Encoding", "Expect")):
        raise PeticionHTTP(400, "SOLICITUD_INVALIDA")
    longitudes = h.headers.get_all("Content-Length", [])
    if len(longitudes) != 1 or not re.fullmatch(r"[0-9]+", longitudes[0]):
        raise PeticionHTTP(400, "SOLICITUD_INVALIDA")
    ntexto = longitudes[0].lstrip("0") or "0"
    if len(ntexto) > len(str(MAX_BYTES)) or int(ntexto) > MAX_BYTES:
        raise PeticionHTTP(413, "CUERPO_DEMASIADO_GRANDE")
    tipos = h.headers.get_all("Content-Type", [])
    if int(ntexto) == 0 or len(tipos) != 1 or not re.fullmatch(
            r'application/json(?:\s*;\s*charset\s*=\s*(?:utf-8|"utf-8"))?', tipos[0], re.I):
        raise PeticionHTTP(400, "SOLICITUD_INVALIDA")
    try:
        b = h.leer_cuerpo(int(ntexto))
        if len(b) != int(ntexto):
            raise ValueError()
        return json.loads(b.decode("utf-8"), object_pairs_hook=sin_duplicados, parse_constant=no_constante)
    except (ValueError, UnicodeError, RecursionError, TimeoutError, OSError):
        raise PeticionHTTP(400, "SOLICITUD_INVALIDA") from None


def responder(h, status, obj):
    if status>=400:h.descartar_cuerpo_rechazado()
    b = json.dumps(obj, ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode("ascii")
    h.close_connection = True
    h.send_response(status)
    h.send_header("Content-Type", "application/json; charset=utf-8")
    h.send_header("Cache-Control", "no-store")
    h.send_header("X-Content-Type-Options", "nosniff")
    h.send_header("Connection", "close")
    h.send_header("Content-Length", str(len(b)))
    h.end_headers()
    if h.command != "HEAD":
        h.wfile.write(b)


def error(h, status, codigo):
    return responder(h, status, {"error": {"codigo": codigo}})


class WebRO:
    def __init__(self, ruta, escritor_token, web_token, entorno):
        if entorno not in (INTEGRACION, PRODUCCION):
            raise ValueError("MODO_WEB_INVALIDO")
        self.ruta, self.entorno = ruta, entorno
        self._token = validar_token(web_token).encode("ascii")
        if hmac.compare_digest(self._token, escritor_token.lower().encode("ascii")):
            raise ValueError("CREDENCIALES_NO_INDEPENDIENTES")
        self.turnos = BoundedSemaphore(2)
        self.key = hmac.digest(self._token, b"city08:cursor:integrado:v1", "sha256")
        # Valida entorno y base antes de habilitar rutas. No abre ni crea estado lateral.
        salud_web(self.ruta, self.entorno)

    def autorizado(self, h):
        vals = h.headers.get_all(HEADER_WEB, [])
        if len(vals) != 1 or h.headers.get_all("X-City-Token", []):
            return False
        try:
            candidato = vals[0].encode("ascii")
        except UnicodeError:
            return False
        return hmac.compare_digest(self._token, candidato)

    def despachar(self, h):
        if not self.autorizado(h):
            return error(h, 401, "NO_AUTORIZADO")
        if h.path not in (RUTA_WEB_SALUD, RUTA_CONSULTA):
            return error(h, 404, "RUTA_NO_PERMITIDA")
        if (h.path, h.command) not in ((RUTA_WEB_SALUD, "GET"), (RUTA_CONSULTA, "POST")):
            return error(h, 405, "METODO_NO_PERMITIDO")
        # Leer/validar el cuerpo antes de consumir un turno de consulta.
        try:
            pedido=None if h.path == RUTA_WEB_SALUD else cuerpo(h)
        except PeticionHTTP as e:
            return error(h,e.status,e.codigo)
        if not self.turnos.acquire(blocking=False):
            return error(h,503,"LECTOR_OCUPADO")
        try:
            data = salud_web(self.ruta, self.entorno) if h.path == RUTA_WEB_SALUD else ejecutar_web(
                self.ruta, self.entorno, pedido, self.key)
        except PeticionHTTP as e:
            return error(h, e.status, e.codigo)
        except CursorObsoleto:
            return error(h, 409, "CURSOR_OBSOLETO")
        except SolicitudInvalida:
            return error(h, 400, "SOLICITUD_INVALIDA")
        except BaseNoDisponible:
            return error(h, 503, "BASE_WEB_NO_DISPONIBLE")
        except Exception:
            return error(h, 503, "SERVICIO_NO_DISPONIBLE")
        finally:
            self.turnos.release()
        try:
            return responder(h, 200, data)
        except (OSError, ValueError):
            h.close_connection = True
