"""API del agente en demo aislado, sin endpoints legados ni arranque de producción."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import hmac,json,re,threading,os
from contextlib import closing
from time import monotonic
from city04.db import conectar, ErrorCity, verificar
from registro import Conflicto
from entorno_prod import verificar_base, escritura_autorizada
from consultas07 import ejecutar
import captura08
from contrato08 import HEADER_WEB, INTEGRACION
from web_http08 import WebRO, error as error_web
LOCK=threading.RLock()
# Cota de transporte para descartar solicitudes rechazadas, no para autorizar cuerpos.
MAX_DESCARTE=16384
PLAZO_DESCARTE=1.0
RUTAS={"/v1/consultas/ejecutar":ejecutar,"/v1/captura/procesar":captura08.procesar,"/v1/captura/marcar":captura08.marcar}
def servidor(ruta,token,bind=("127.0.0.1",8080),*,web_token=None,web_entorno=INTEGRACION):
    if not __debug__:raise ValueError("OPTIMIZACION_NO_ADMITIDA")
    if bind[0]!="127.0.0.1":raise ValueError("BIND_DEMO_SOLO_LOOPBACK")
    if Path(ruta).is_symlink():raise ValueError("BASE_DEMO_INVALIDA")
    if web_entorno!=INTEGRACION:raise ValueError("SOLO_DEMO")
    if not re.fullmatch(r"[A-Fa-f0-9]{64}",token):raise ValueError("TOKEN_INVALIDO")
    web=WebRO(ruta,token,web_token,web_entorno) if web_token is not None else None
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup();self.connection.settimeout(15)
            self._cuerpo_tratado=False
        def log_message(self,*a):pass
        def leer_cuerpo(self,n):
            self._cuerpo_tratado=True
            return self.rfile.read(n)
        def descartar_cuerpo_rechazado(self):
            # Si el cliente aún está enviando un POST, cerrar con bytes pendientes puede
            # resetear TCP antes de que lea el error HTTP (también en Windows).
            # Sólo drenar longitud inequívoca, pequeña y con plazo total acotado.
            # Nunca interpretar datos rechazados ni ejecutar una ruta.
            if self._cuerpo_tratado:return
            self._cuerpo_tratado=True
            if any(self.headers.get_all(k,[]) for k in ("Transfer-Encoding","Expect")):return
            ls=self.headers.get_all("Content-Length",[])
            if len(ls)!=1 or not re.fullmatch("[0-9]+",ls[0]):return
            ntexto=ls[0].lstrip("0") or "0"
            if len(ntexto)>len(str(MAX_DESCARTE)):return
            restante=int(ntexto)
            if not 0<restante<=MAX_DESCARTE:return
            anterior=self.connection.gettimeout()
            fin=monotonic()+PLAZO_DESCARTE
            try:
                while restante:
                    plazo=fin-monotonic()
                    if plazo<=0:break
                    self.connection.settimeout(plazo)
                    b=self.rfile.read1(min(restante,4096))
                    if not b:break
                    restante-=len(b)
            except (OSError,ValueError):
                pass
            finally:
                self.connection.settimeout(anterior)
        def responder(self,status,objeto):
            if status>=400:self.descartar_cuerpo_rechazado()
            self.close_connection=True
            b=json.dumps(objeto,ensure_ascii=False,separators=(",",":")).encode()
            self.send_response(status);self.send_header("Content-Type","application/json");self.send_header("Cache-Control","no-store");self.send_header("Connection","close");self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
        def auth(self):
            valores=self.headers.get_all("X-City-Token",[])
            return len(valores)==1 and hmac.compare_digest(valores[0].encode(),token.encode())
        def ruta_web(self):
            # El namespace y cualquier intento de usar credencial web nunca llegan al escritor.
            return self.path.startswith("/v1/web/") or bool(self.headers.get_all(HEADER_WEB,[]))
        def despachar_web(self):
            if web is None:return error_web(self,404,"RUTA_NO_PERMITIDA")
            return web.despachar(self)
        def __getattr__(self,nombre):
            if nombre.startswith("do_") and hasattr(self,"headers") and self.ruta_web():
                return self.despachar_web
            raise AttributeError(nombre)
        def do_GET(self):
            if self.ruta_web():return self.despachar_web()
            if not self.auth():return self.responder(401,{"error":"NO_AUTORIZADO"})
            if self.path!="/health":return self.responder(404,{"error":"RUTA_NO_PERMITIDA"})
            try:
                with closing(conectar(ruta,lectura=True)) as c:verificar_base(c)
                w=escritura_autorizada(ruta)
                return self.responder(200,{"estado":"OK","entorno":"ENSAYO_INTEGRACION","version":"1.1.0-prod.1","solo_lectura":not w,"modo_escritura":"AUTORIZADA" if w else "BLOQUEADA","captura_unificada":w})
            except Exception:return self.responder(503,{"error":"BASE_NO_DISPONIBLE"})
        def do_POST(self):
            if self.ruta_web():return self.despachar_web()
            if not self.auth():return self.responder(401,{"error":"NO_AUTORIZADO"})
            if self.path not in RUTAS:return self.responder(404,{"error":"RUTA_NO_PERMITIDA"})
            try:
                with LOCK:
                    if self.path!="/v1/consultas/ejecutar" and not escritura_autorizada(ruta):
                        status,r=423,{"error":"ESCRITURA_BLOQUEADA"}
                    else:
                        if self.headers.get("Content-Type","").split(";")[0].strip().lower()!="application/json":raise ValueError()
                        n=int(self.headers.get("Content-Length","0"))
                        if not 1<=n<=4096:raise ValueError()
                        def sin_dup(p):
                            d=dict(p)
                            if len(d)!=len(p):raise ValueError()
                            return d
                        cuerpo=self.leer_cuerpo(n)
                        if len(cuerpo)!=n:raise ValueError()
                        d=json.loads(cuerpo,object_pairs_hook=sin_dup)
                        with closing(conectar(ruta,lectura=True)) as c:verificar_base(c)
                        r=RUTAS[self.path](ruta,d)
                        status=200
            except Conflicto:return self.responder(409,{"error":"CONFLICTO_IDEMPOTENTE"})
            except (ErrorCity,ValueError,UnicodeError):return self.responder(400,{"error":"SOLICITUD_NO_VALIDADA"})
            except Exception:return self.responder(503,{"error":"RESULTADO_NO_CONFIRMADO"})
            return self.responder(status,r)
    return ThreadingHTTPServer(bind,Handler)
if __name__=="__main__":
    raise SystemExit("Servidor demo: usar el verificador; instalación en 08R.3. No existe arranque de producción.")
