"""Infraestructura local; migraciones con huella y una transaccion por version."""
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone, date
from pathlib import Path

MIGRACIONES = Path(__file__).resolve().parents[1] / "migrations"
MAX_CENTAVOS = 10**15

class ErrorCity(ValueError):
    pass

def canon(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def ahora():
    return datetime.now(timezone.utc).isoformat()

def fecha(valor):
    if type(valor) is not str:
        raise ErrorCity("Fecha ISO local requerida")
    try:
        if date.fromisoformat(valor).isoformat() != valor:
            raise ValueError()
    except ValueError:
        raise ErrorCity("Fecha ISO local YYYY-MM-DD requerida") from None
    return valor

def monto(valor, *, cero=False):
    if type(valor) is not int or not (int(not cero) <= valor <= MAX_CENTAVOS):
        raise ErrorCity("Importe entero exacto en centavos fuera de rango")
    return valor

def conectar(ruta, *, lectura=False):
    ruta = Path(ruta).resolve()
    c = sqlite3.connect(ruta.as_uri()+"?mode=ro",uri=True,isolation_level=None,timeout=10) if lectura else sqlite3.connect(ruta,isolation_level=None,timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA busy_timeout=10000")
    if lectura:
        c.execute("PRAGMA query_only=ON")
    else:
        c.execute("PRAGMA synchronous=FULL")
    return c

@contextmanager
def transaccion(c):
    c.execute("BEGIN IMMEDIATE")
    try:
        yield
        c.commit()
    except BaseException:
        c.rollback()
        raise

def sentencias(sql):
    # complete_statement entiende los ; internos de los triggers.
    buf = ""
    for linea in sql.splitlines(keepends=True):
        buf += linea
        if sqlite3.complete_statement(buf):
            yield buf
            buf = ""
    if buf.strip():
        raise ErrorCity("SQL de migracion incompleto")

def migrar(c):
    if sqlite3.sqlite_version_info < (3,37):
        raise ErrorCity("Se requiere SQLite >= 3.37 (STRICT)")
    with transaccion(c):
        c.execute("CREATE TABLE IF NOT EXISTS migraciones(version INTEGER PRIMARY KEY, nombre TEXT NOT NULL, sha256 TEXT NOT NULL, aplicada_utc TEXT NOT NULL) STRICT")
    archivos = sorted(MIGRACIONES.glob("*.sql"))
    esperados = list(range(1,len(archivos)+1))
    if [int(p.name.split("_")[0]) for p in archivos] != esperados:
        raise ErrorCity("Migraciones no consecutivas")
    with transaccion(c):
        actuales = list(c.execute("SELECT version,nombre,sha256 FROM migraciones ORDER BY version"))
        if [r["version"] for r in actuales] != esperados[:len(actuales)] or len(actuales)>len(archivos):
            raise ErrorCity("Version de esquema no soportada")
        for r,p in zip(actuales,archivos):
            if r["nombre"]!=p.name or r["sha256"]!=sha(p.read_bytes()):
                raise ErrorCity("Migracion aplicada alterada")
    for p in archivos:
        v = int(p.name.split("_")[0])
        b = p.read_bytes()
        with transaccion(c):
            prev = c.execute("SELECT nombre,sha256 FROM migraciones WHERE version=?",(v,)).fetchone()
            if prev:
                if tuple(prev)!=(p.name,sha(b)):
                    raise ErrorCity("Migracion aplicada alterada")
                continue
            for stmt in sentencias(b.decode("utf-8")):
                c.execute(stmt)
            c.execute("INSERT INTO migraciones VALUES(?,?,?,?)",(v,p.name,sha(b),ahora()))
            c.execute(f"PRAGMA user_version={v}")
    return len(archivos)

def verificar(c):
    if c.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or c.execute("PRAGMA foreign_key_check").fetchone():
        raise ErrorCity("Base no integra")
    if c.execute("SELECT 1 FROM movimientos WHERE estado<>'CONTABILIZADO'").fetchone():
        raise ErrorCity("Borrador persistido incorrectamente")
    if c.execute("""SELECT 1 FROM movimientos m LEFT JOIN efectos e ON m.id=e.movimiento_id
         GROUP BY m.id HAVING count(e.linea)<2 OR sum(e.importe_centavos)<>0""").fetchone():
        raise ErrorCity("Asiento desbalanceado")
    if c.execute("""SELECT 1 FROM movimientos m WHERE NOT EXISTS
        (SELECT 1 FROM movimiento_origen o WHERE o.movimiento_id=m.id AND o.rol='PRINCIPAL')""").fetchone():
        raise ErrorCity("Movimiento sin origen principal")
    if c.execute("""SELECT 1 FROM historial_analitico h LEFT JOIN uso_analitico u USING(registro_origen_id)
        WHERE u.registro_origen_id IS NULL""").fetchone():
        raise ErrorCity("Historia sin politica de uso")
    if c.execute("""SELECT 1 FROM registros_origen r LEFT JOIN historial_analitico h ON h.registro_origen_id=r.id
        WHERE r.fuente='EXCEL' AND h.id IS NULL""").fetchone():
        raise ErrorCity("Origen historico sin fila analitica")
    return True
