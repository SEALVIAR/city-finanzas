"""Frontera del perfil DEMO: catálogo confirmado, origen ficticio y estado separado."""
import os, json, hashlib, sqlite3
from pathlib import Path
from city04.db import ErrorCity, MIGRACIONES, canon

from perfil import cargar
PERFIL = cargar()
CATALOGO = PERFIL.catalogo
DISP=frozenset(k for k,(_,t) in CATALOGO.items() if t in ("EFECTIVO","BANCO","BILLETERA"))
TARJETAS=frozenset(k for k,(_,t) in CATALOGO.items() if t=="TARJETA")
POR_COBRAR=PERFIL.por_cobrar
POR_PAGAR=PERFIL.por_pagar
ALIAS=PERFIL.alias
MARCA_HISTORIAL="city08r:demo:historial:v1"
MARCA_APERTURA="fixture:apertura"

def normalizar_cuenta(q):
    try:return ALIAS[q.casefold()]
    except KeyError:raise ValueError("CUENTA_AMBIGUA_O_NO_ADMITIDA") from None

def estado_dir(ruta):
    valor=os.environ.get("CITY_STATE")
    if not valor:raise ErrorCity("ESTADO_DEMO_REQUERIDO")
    p=Path(valor)
    if not p.is_dir() or p.is_symlink():raise ErrorCity("ESTADO_DEMO_INVALIDO")
    return p.resolve()

def verificar_base(c):
    corte=c.execute("SELECT fecha,estado FROM corte WHERE id=1").fetchone()
    if not corte or tuple(corte)!=(PERFIL.corte,"ACTIVO"):
        raise ErrorCity("CORTE_DEMO_NO_COINCIDE")
    if c.execute("SELECT 1 FROM solicitudes_escritura WHERE clave LIKE 'demo07:%' OR clave LIKE 'demo09:%' LIMIT 1").fetchone():
        raise ErrorCity("BASE_DE_ENSAYO_ANTERIOR_PROHIBIDA")
    marca=c.execute("SELECT 1 FROM solicitudes_escritura WHERE clave=?",(MARCA_APERTURA,)).fetchone()
    lotes=[tuple(r) for r in c.execute("SELECT id,manifiesto_json,huella_evidencia FROM lotes_historial")]
    if not marca or lotes!=[(MARCA_HISTORIAL,canon({"sintetico":True,"perfil":PERFIL.huella}),PERFIL.huella)]:
        raise ErrorCity("MARCA_DEMO_NO_COINCIDE")
    if c.execute("SELECT 1 FROM registros_origen WHERE fuente='EXCEL' AND (lote_id<>? OR huella_archivo<>?) LIMIT 1",(MARCA_HISTORIAL,PERFIL.huella)).fetchone():
        raise ErrorCity("ORIGEN_DEMO_NO_COINCIDE")
    conteos=dict(c.execute("SELECT estado_revision,count(*) FROM registros_origen WHERE fuente='EXCEL' GROUP BY estado_revision"))
    h=PERFIL.historico
    if conteos!={"ACEPTADO":h["ANALITICO_BRUTO"]+h["SOLO_DESCRIPTIVO"],"EXCLUIDO":h["EXCLUIDO"],"PENDIENTE":h["PENDIENTE"]}:
        raise ErrorCity("HISTORICO_DEMO_NO_COINCIDE")
    usos=dict(c.execute("SELECT u.uso_analitico,count(*) FROM uso_analitico u JOIN registros_origen r ON r.id=u.registro_origen_id WHERE r.fuente='EXCEL' GROUP BY u.uso_analitico"))
    if usos!=dict(h):raise ErrorCity("USOS_DEMO_NO_COINCIDEN")
    cuentas={r[0]:tuple(r)[1:] for r in c.execute("SELECT id,clase,tipo FROM cuentas WHERE activa=1 AND permite_movimientos=1 AND clase IN ('ACTIVO','PASIVO')")}
    if cuentas!=CATALOGO:raise ErrorCity("CATALOGO_DEMO_NO_COINCIDE")
    esperado=[(int(p.name.split("_")[0]),p.name,hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(MIGRACIONES.glob("*.sql"))]
    if [tuple(r) for r in c.execute("SELECT version,nombre,sha256 FROM migraciones ORDER BY version")]!=esperado or len(esperado)!=3 or c.execute("PRAGMA user_version").fetchone()[0]!=3:
        raise ErrorCity("MIGRACIONES_NO_COINCIDEN")
    return True

def huella_logica(c):
    h=hashlib.sha256()
    def agregar(x):
        b=repr(x).encode("utf-8");h.update(len(b).to_bytes(8,"big"));h.update(b)
    esquema=[tuple(r) for r in c.execute("SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name")]
    agregar(esquema)
    for t in [r[1] for r in esquema if r[0]=="table"]:
        agregar(t);agregar(sorted((tuple(r) for r in c.execute('SELECT * FROM "'+t.replace('"','""')+'"')),key=repr))
    return h.hexdigest()

def marca(ruta):
    if Path(ruta).is_symlink():raise ErrorCity("BASE_DEMO_INVALIDA")
    from captura08 import configuracion
    from ia10 import config
    from city04.db import conectar
    from contextlib import closing
    with closing(conectar(ruta,lectura=True)) as c:
        verificar_base(c)
        apertura=c.execute("SELECT apertura_id FROM corte WHERE id=1").fetchone()[0]
    # Version del contrato de autorizacion, NO version del servicio. No se cambia al añadir UI.
    datos={"entorno":"ENSAYO_INTEGRACION","apertura":apertura,"perfil":PERFIL.huella,"libro":str(Path(ruta).resolve()),"estado":str(estado_dir(ruta)),"config":configuracion(ruta),"ia":config(ruta),"version":"city08r-demo-1"}
    return hashlib.sha256(canon(datos).encode()).hexdigest()
def autorizacion_path(ruta):return estado_dir(ruta)/"escritura_demo_autorizada.json"
def escritura_autorizada(ruta):
    if os.environ.get("CITY_WRITE_MOUNT")!="1":return False
    try:
        p=autorizacion_path(ruta)
        return p.is_file() and not p.is_symlink() and json.loads(p.read_text(encoding="utf-8"))=={"autorizacion":marca(ruta)}
    except (OSError,ValueError,ErrorCity,TypeError,KeyError,RuntimeError,sqlite3.Error):return False
