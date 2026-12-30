"""Acciones cerradas, sin IA ni interpretación libre de callbacks."""
import json,re
from city04.db import ErrorCity
MENU={"s":"SALDOS","r":"RESUMEN MES","g":"GASTOS MES","i":"INGRESOS MES","m":"MOVIMIENTOS 5","o":"OBLIGACIONES"}
MENU_TEXTO="City — Consulta financiera\nEntorno: ENSAYO_INTEGRACION · Solo lectura\n\nMenú de consultas\n"
def comando(e):
    try:v=json.loads(e["texto_original_json"])
    except (TypeError,ValueError) as ex:raise ErrorCity("TEXTO_JSON_INVALIDO") from ex
    if e["tipo_update"]=="message":
        if type(v) is not str:raise ErrorCity("TEXTO_JSON_INVALIDO")
        return "/consulta MENU" if v.lower()=="/menu" else v
    if e["tipo_update"]!="callback_query" or type(v) is not dict or set(v)!={"callback_id","data"}:
        raise ErrorCity("CALLBACK_INVALIDO")
    if type(v["callback_id"]) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",v["callback_id"]) or type(v["data"]) is not str:
        raise ErrorCity("CALLBACK_INVALIDO")
    m=re.fullmatch(r"v11:([cx]):([0-9a-f]{24})",v["data"])
    if m:return ("/confirmar " if m[1]=="c" else "/cancelar ")+m[2]
    m=re.fullmatch(r"v11:q:([srgimo])",v["data"])
    if m:return "/consulta "+MENU[m[1]]
    raise ErrorCity("CALLBACK_INVALIDO")
