"""Perfil explícito, validado y exclusivamente DEMO en esta entrega.

No cargar datos de producción ni permitir fallback. Los parámetros se congelan
al importar el backend. No se vuelven a leer durante una solicitud.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path
from types import MappingProxyType
import json, os, re
from city04.db import ErrorCity, canon, fecha

TIPOS = {"BANCO":"ACTIVO", "EFECTIVO":"ACTIVO", "BILLETERA":"ACTIVO",
         "TARJETA":"PASIVO", "PRESTAMOS_POR_COBRAR":"ACTIVO", "DEUDAS_POR_PAGAR":"PASIVO"}
USOS = {"ANALITICO_BRUTO", "SOLO_DESCRIPTIVO", "PENDIENTE", "EXCLUIDO"}
CAMPOS = {"version","modo","corte","fecha_economica","cuentas","alias","por_cobrar","por_pagar","historico"}
DEMO_ID = re.compile(r"demo_[a-z][a-z0-9_]{0,30}")
ALIAS_VALIDO = re.compile(r"demo[ _][a-z0-9áéíóúñ _]{1,60}")

def sin_duplicados(pares):
    d = dict(pares)
    if len(d) != len(pares):
        raise ValueError("JSON_DUPLICADO")
    return d

@dataclass(frozen=True)
class Perfil:
    corte: str
    fecha_economica: str
    inicio: str
    desde09: str
    catalogo: MappingProxyType
    alias: MappingProxyType
    por_cobrar: str
    por_pagar: str
    historico: MappingProxyType
    huella: str

def validar(d):
    def exigir(ok):
        if not ok: raise ErrorCity("PERFIL_DEMO_INVALIDO")
    exigir(type(d) is dict and set(d)==CAMPOS and type(d["version"]) is int and d["version"]==1 and d["modo"]=="DEMO")
    corte=fecha(d["corte"]); fin=fecha(d["fecha_economica"])
    exigir(corte<fin)
    inicio=(date.fromisoformat(corte)+timedelta(days=1)).isoformat()
    cuentas=d["cuentas"]
    exigir(type(cuentas) is dict and 3<=len(cuentas)<=30)
    for k,v in cuentas.items():
        exigir(type(k) is str and DEMO_ID.fullmatch(k) and type(v) is list and len(v)==2
               and all(type(s) is str for s in v) and v[1] in TIPOS and v[0]==TIPOS[v[1]])
    exigir(any(v[1] in ("BANCO","EFECTIVO","BILLETERA") for v in cuentas.values()))
    for campo,t in (("por_cobrar","PRESTAMOS_POR_COBRAR"),("por_pagar","DEUDAS_POR_PAGAR")):
        exigir(type(d[campo]) is str and d[campo] in cuentas and cuentas[d[campo]][1]==t)
        exigir(sum(v[1]==t for v in cuentas.values())==1)
    admitidas={k for k,v in cuentas.items() if v[1] in ("BANCO","EFECTIVO","BILLETERA","TARJETA")}
    alias={k:k for k in admitidas}
    exigir(type(d["alias"]) is dict and len(d["alias"])<=60)
    for k,v in d["alias"].items():
        exigir(type(k) is str and ALIAS_VALIDO.fullmatch(k) and k==k.strip() and type(v) is str and v in admitidas)
        exigir(k not in alias or alias[k]==v)
        alias[k]=v
    hist=d["historico"]
    exigir(type(hist) is dict and set(hist)==USOS and all(type(v) is int and 1<=v<=100 for v in hist.values()))
    return Perfil(corte,fin,inicio,inicio+"T05:00:00.000Z",
                  MappingProxyType({k:tuple(v) for k,v in cuentas.items()}),MappingProxyType(alias),
                  d["por_cobrar"],d["por_pagar"],MappingProxyType(dict(hist)),sha256(canon(d).encode()).hexdigest())

def cargar(ruta=None):
    if ruta is None: ruta=os.environ.get("CITY_PROFILE")
    if not ruta: raise ErrorCity("PERFIL_DEMO_REQUERIDO")
    p=Path(ruta)
    try:
        if not p.is_file() or p.is_symlink() or p.stat().st_size>32768:raise ValueError()
        d=json.loads(p.read_text(encoding="utf-8"),object_pairs_hook=sin_duplicados)
        return validar(d)
    except (OSError,ValueError,TypeError,OverflowError,AttributeError):
        raise ErrorCity("PERFIL_DEMO_INVALIDO") from None
