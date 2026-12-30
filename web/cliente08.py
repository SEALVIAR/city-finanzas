"""Cliente HTTP Python para el lector de ensayo; solo loopback, sin proxies ni redirects."""
from http.client import HTTPConnection, HTTPException
import json
import re
from contrato08 import validar_token, RUTA_CONSULTA, RUTA_SALUD, HOST, VERSION, ENTORNO, INTEGRACION, PRODUCCION, HEADER_WEB, RUTA_WEB_SALUD

class ErrorAPI(RuntimeError):
    def __init__(self,status,codigo):
        self.status,self.codigo=status,codigo
        super().__init__(f"HTTP {status}: {codigo}")

class Cliente08:
    def __init__(self,puerto,token,*,host=HOST,entorno=ENTORNO):
        if type(puerto) is not int or not 1<=puerto<=65535:
            raise ValueError("PUERTO_INVALIDO")
        permitidos={ENTORNO:(HOST,"city08-api"),
                    INTEGRACION:(HOST,"backend-integracion")}
        if entorno not in permitidos or host not in permitidos[entorno]:
            raise ValueError("HOST_NO_PERMITIDO")
        self.entorno=entorno
        self.header="X-City-Token" if entorno==ENTORNO else HEADER_WEB
        self.ruta_salud=RUTA_SALUD if entorno==ENTORNO else RUTA_WEB_SALUD
        self.host=host
        self.puerto=puerto
        self._token=validar_token(token)

    def _peticion(self,metodo,ruta,pedido=None):
        h={self.header:self._token}
        cuerpo=None
        if pedido is not None:
            h["Content-Type"]="application/json"
            cuerpo=json.dumps(pedido,ensure_ascii=True,allow_nan=False).encode("ascii")
        c=HTTPConnection(self.host,self.puerto,timeout=15)
        try:
            c.request(metodo,ruta,body=cuerpo,headers=h)
            r=c.getresponse()
            datos=r.read(2_097_153)
            if len(datos)>2_097_152:
                raise ErrorAPI(0,"RESPUESTA_DEMASIADO_GRANDE")
            obj=json.loads(datos)
            if r.status!=200:
                codigo=obj.get("error",{}).get("codigo","RESPUESTA_INVALIDA")
                raise ErrorAPI(r.status,codigo if type(codigo) is str and re.fullmatch("[A-Z0-9_]{1,80}",codigo) else "RESPUESTA_INVALIDA")
            if (type(obj) is not dict or obj.get("entorno")!=self.entorno
                    or obj.get("solo_lectura") is not True or obj.get("version_contrato")!=VERSION):
                raise ErrorAPI(0,"RESPUESTA_NO_AUTORIZADA")
            return obj
        except (OSError,HTTPException,ValueError,AttributeError):
            raise ErrorAPI(0,"API_NO_DISPONIBLE_O_RESPUESTA_INVALIDA") from None
        finally:
            c.close()

    def salud(self):
        r=self._peticion("GET",self.ruta_salud)
        if r.get("estado")!="OK":
            raise ErrorAPI(0,"RESPUESTA_INVALIDA")
        return r

    def consultar(self,nombre,**parametros):
        r=self._peticion("POST",RUTA_CONSULTA,{"consulta":nombre,"parametros":parametros})
        if r.get("consulta")!=nombre or r.get("moneda")!="COP" or type(r.get("resultado")) is not dict:
            raise ErrorAPI(0,"RESPUESTA_INVALIDA")
        return r
