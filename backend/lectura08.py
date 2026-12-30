"""Frontera determinista de consulta de City Web, exclusivamente ENSAYO."""
from contextlib import closing, contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
import hashlib
import sqlite3

from contrato08 import VERSION, ENTORNO, SolicitudInvalida
import avanzadas08 as adv
from city04 import consultas
from city04.db import conectar, verificar, ErrorCity, MIGRACIONES

ROOT = Path(__file__).resolve().parent
RUTA_ENSAYO = ROOT / "ensayo" / "city08_sintetica.sqlite3"
MARCA = "city08:fixture:v1"
CORTE_ENSAYO = "2025-01-31"
CUENTAS_ESPERADAS = frozenset({"demo_banco","demo_efectivo","demo_billetera",
    "demo_cartera","demo_tarjeta","demo_deuda"})
SYS_ESPERADAS = frozenset({"sys:ingreso","sys:gasto","sys:patrimonio"})
CAMPOS = {
    "SALDOS": {"hasta"},
    "RESUMEN": {"desde","hasta"},
    "OBLIGACIONES": {"hasta"},
    "HISTORICO": {"desde","hasta"},
    "CATALOGOS": set(),
    "DASHBOARD": {"desde","hasta","fecha_saldo"},
    "MOVIMIENTOS":{"desde","hasta"},
    "HISTORIAL_FILAS":{"desde","hasta"},
    "SERIES_IG":{"desde","hasta","granularidad","universo"},
    "SERIES_PATRIMONIO":{"desde","hasta","granularidad"},
    "CATEGORIAS_IG":{"desde","hasta"},
    "COBERTURA":{"desde","hasta"},
}

class BaseNoDisponible(RuntimeError):
    pass

def exigir_base(condicion):
    if not condicion:
        raise BaseNoDisponible("BASE_SINTETICA_NO_DISPONIBLE")

def verificar_guardia(c):
    """No acepta el catálogo ni el corte de producción. No escribe ni migra."""
    exigir_base(c.execute("PRAGMA query_only").fetchone()[0] == 1)
    exigir_base(c.execute("PRAGMA user_version").fetchone()[0] == 3)
    esperadas = [(i,p.name,hashlib.sha256(p.read_bytes()).hexdigest())
        for i,p in enumerate(sorted(MIGRACIONES.glob("*.sql")),1)]
    exigir_base(len(esperadas)==3 and
        [tuple(r) for r in c.execute("SELECT version,nombre,sha256 FROM migraciones ORDER BY version")]==esperadas)
    # Comprobación de la forma del esquema relevante, además de hashes e integridad.
    esquema = dict(c.execute("SELECT name,type FROM sqlite_master WHERE type IN ('table','view')"))
    for t in ("migraciones","corte","cuentas","categorias","lotes_historial","solicitudes_escritura",
              "movimientos","efectos","obligaciones","cuotas","verificaciones_saldo","registros_origen"):
        exigir_base(esquema.get(t)=="table")
    for v in ("v_efectos_contabilizados","v_historial_bruto"):
        exigir_base(esquema.get(v)=="view")
    exigir_base([tuple(r) for r in c.execute("SELECT fecha,estado,evidencia FROM corte")]
        ==[(CORTE_ENSAYO,"ACTIVO","APERTURA SINTETICA CIUDAD 08")])
    exigir_base([tuple(r) for r in c.execute("SELECT id,manifiesto_json,huella_evidencia FROM lotes_historial")]
        ==[(MARCA,'{"sintetico":true}',hashlib.sha256(MARCA.encode()).hexdigest())])
    ids = {r[0] for r in c.execute("SELECT id FROM cuentas")}
    exigir_base(ids == CUENTAS_ESPERADAS | SYS_ESPERADAS)
    claves = {r[0] for r in c.execute("SELECT clave FROM solicitudes_escritura")}
    prefijo = MARCA+":"
    exigir_base({prefijo+"catalogo",prefijo+"apertura"}<=claves
        and all(k.startswith(prefijo) for k in claves))
    for r in c.execute("SELECT id,fuente,lote_id,referencia_origen FROM registros_origen"):
        if r["fuente"]=="EXCEL":
            exigir_base(r["lote_id"]==MARCA and r["id"].startswith(prefijo+"hist:"))
        else:
            exigir_base(r["fuente"]=="MANUAL" and r["referencia_origen"].startswith(prefijo))
    exigir_base(all(r[0].startswith("demo_") for r in c.execute("SELECT id FROM categorias")))
    exigir_base(all(r[0].startswith("demo_") for r in c.execute("SELECT id FROM obligaciones")))

@contextmanager
def lectura(ruta, *, integral=False):
    """Una conexión y una transacción por respuesta. Nunca usa el escritor."""
    p = Path(ruta)
    try:
        exigir_base(p.name==RUTA_ENSAYO.name and not p.is_symlink()
                     and not p.parent.is_symlink() and p.is_file())
        with closing(conectar(p,lectura=True)) as c:
            c.execute("BEGIN")
            verificar_guardia(c)
            if integral:
                exigir_base(verificar(c))
            yield c
            # El cierre de conexión finaliza la transacción de solo lectura.
    except (sqlite3.Error, OSError, ErrorCity, TypeError, KeyError, IndexError):
        raise BaseNoDisponible("BASE_SINTETICA_NO_DISPONIBLE") from None

def validar_fecha(v):
    if type(v) is not str:
        raise SolicitudInvalida("SOLICITUD_INVALIDA")
    try:
        resultado = date.fromisoformat(v)
    except ValueError:
        raise SolicitudInvalida("SOLICITUD_INVALIDA") from None
    if resultado.isoformat()!=v or not date(2023,1,1)<=resultado<=date(2100,12,31):
        raise SolicitudInvalida("SOLICITUD_INVALIDA")
    return resultado

def validar(pedido):
    """Lista cerrada y fechas explícitas. El cliente jamás proporciona SQL."""
    if type(pedido) is not dict or set(pedido)!={"consulta","parametros"}:
        raise SolicitudInvalida("SOLICITUD_INVALIDA")
    nombre,p = pedido["consulta"],pedido["parametros"]
    if type(nombre) is not str or nombre not in CAMPOS or type(p) is not dict or not CAMPOS[nombre]<=set(p)<=CAMPOS[nombre]|adv.OPCIONALES.get(nombre,set()):
        raise SolicitudInvalida("SOLICITUD_INVALIDA")
    fechas = {k:validar_fecha(v) for k,v in p.items() if k in {"desde","hasta","fecha_saldo"}}
    if "desde" in fechas:
        d,h = fechas["desde"],fechas["hasta"]
        try:
            aniversario = d.replace(year=d.year+10)
        except ValueError:  # 29 de febrero: aniversario en 28 de febrero
            aniversario = d.replace(year=d.year+10,day=28)
        if not d<=h<aniversario:
            raise SolicitudInvalida("SOLICITUD_INVALIDA")
    return nombre,adv.validar_extra(nombre,p)

def saldos(c,hasta):
    return dict(consultas.saldos(c,hasta),universo="OPERATIVO")

def resumen(c,desde,hasta):
    r = consultas.ingresos_gastos(c,desde,hasta)
    i,g = r["ingresos_centavos"],r["gastos_centavos"]
    return dict(r,resultado_neto_centavos=i-g if i is not None and g is not None else None)

def catalogos(c):
    # Solo campos públicos del catálogo financiero; sin cuentas sys ni contenido original.
    return {"universo":"CATALOGO_OPERATIVO",
            "estado":"CATALOGO_REGISTRADO",
            "cuentas":[dict(r) for r in c.execute("""SELECT id,nombre,clase,tipo,activa
                FROM cuentas WHERE clase IN ('ACTIVO','PASIVO') AND permite_movimientos=1 ORDER BY id""")],
            "categorias":[dict(r) for r in c.execute("""SELECT id,nombre,tipo,padre_id,activa
                FROM categorias ORDER BY id""")]}

def resultado(c,nombre,p,key=None):
    if nombre=="SALDOS":
        return saldos(c,p["hasta"])
    if nombre=="RESUMEN":
        return resumen(c,p["desde"],p["hasta"])
    if nombre=="OBLIGACIONES":
        return dict(consultas.obligaciones(c,p["hasta"]),universo="OPERATIVO",hasta=p["hasta"],saldos=saldos(c,p["hasta"]))
    if nombre=="HISTORICO":
        return consultas.historial_bruto(c,p["desde"],p["hasta"])
    if nombre=="CATALOGOS":
        return catalogos(c)
    if nombre=="DASHBOARD":
        # Ambas consultas comparten la misma conexión y snapshot de lectura.
        return {"universo":"OPERATIVO","saldos":saldos(c,p["fecha_saldo"]),
                "resumen":resumen(c,p["desde"],p["hasta"])}
    if nombre=="MOVIMIENTOS": return adv.movimientos(c,p,key)
    if nombre=="HISTORIAL_FILAS": return adv.historial_filas(c,p,key)
    if nombre=="SERIES_IG": return adv.series_ig(c,p)
    if nombre=="SERIES_PATRIMONIO": return adv.series_patrimonio(c,p)
    if nombre=="CATEGORIAS_IG": return adv.categorias_ig(c,p)
    if nombre=="COBERTURA": return adv.cobertura(c,p)
    raise SolicitudInvalida("SOLICITUD_INVALIDA")

def ejecutar(ruta,pedido,key=None):
    nombre,p = validar(pedido)
    with lectura(ruta) as c:
        r = resultado(c,nombre,p,key)
        return {"entorno":ENTORNO,"solo_lectura":True,"version_contrato":VERSION,
                "moneda":"COP","consulta":nombre,
                "consultado_utc":datetime.now(timezone.utc).isoformat().replace("+00:00","Z"),
                "corte":consultas.corte(c),"resultado":r}

def salud(ruta):
    with lectura(ruta):
        return {"estado":"OK","entorno":ENTORNO,"solo_lectura":True,"version_contrato":VERSION}
