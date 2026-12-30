"""Bandeja durable de avisos de aclaración, producción; no conecta a Telegram."""
from contextlib import closing
from city04.db import conectar, transaccion, ErrorCity
from registro import validar_entrada, Conflicto, CAPTURA_AUTORIZADA
from reconciliacion import clave
from outbox import utc, campos, referencia, salida
import outbox

TABLA="avisos_aclaracion_city07_v1"
PLANTILLA="aviso-aclaracion-v1"
MOTIVOS={
 "FORMATO_NO_ADMITIDO":"El formato del mensaje no es admitido.",
 "CUENTA_NO_ADMITIDA":"La cuenta no está admitida; usa un identificador real autorizado.",
 "TRANSFERENCIA_INVALIDA":"La transferencia no tiene origen y destino distintos.",
 "DESCRIPCION_INVALIDA":"La descripción no cumple el formato.",
 "IMPORTE_INVALIDO":"El importe falta o no es válido en el formato de City.",
 "LINEA_INVALIDA":"Hay una línea vacía o un carácter no admitido.",
 "LONGITUD_TEXTO_NO_ADMITIDA":"La longitud del texto no está admitida.",
 "NUMERO_LINEAS_NO_ADMITIDO":"El número de líneas excede el límite admitido."
}

def inicializar(c):
    """Migración aditiva propia del adaptador; no modifica City04."""
    with transaccion(c):
        c.execute("""CREATE TABLE IF NOT EXISTS avisos_aclaracion_city07_v1 (
          resultado_ref TEXT PRIMARY KEY REFERENCES pendientes_operativos(clave),
          plantilla TEXT NOT NULL, mensaje TEXT NOT NULL,
          estado TEXT NOT NULL CHECK(estado IN
            ('PENDIENTE','ENVIANDO','ENVIADA','ERROR_REINTENTABLE','ERROR_FINAL','INCIERTA')),
          intentos INTEGER NOT NULL DEFAULT 0 CHECK(intentos BETWEEN 0 AND 5),
          creada_utc TEXT NOT NULL, actualizada_utc TEXT NOT NULL,
          lease_id TEXT UNIQUE, lease_hasta_utc TEXT, proximo_intento_utc TEXT,
          telegram_message_id TEXT, error_codigo TEXT,
          ultimo_resultado_json TEXT CHECK(ultimo_resultado_json IS NULL OR json_valid(ultimo_resultado_json))
        ) STRICT""")
        c.execute("""CREATE INDEX IF NOT EXISTS avisos_aclaracion_city07_estado
          ON avisos_aclaracion_city07_v1(estado,proximo_intento_utc,creada_utc)""")
        c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS aviso_aclaracion_recibo_unico
          ON avisos_aclaracion_city07_v1(telegram_message_id) WHERE telegram_message_id IS NOT NULL""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS aviso_aclaracion_contenido_inmutable
          BEFORE UPDATE OF resultado_ref,plantilla,mensaje,creada_utc ON avisos_aclaracion_city07_v1
          BEGIN SELECT RAISE(ABORT,'Conservar aviso original'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS aviso_aclaracion_no_borrar
          BEFORE DELETE ON avisos_aclaracion_city07_v1
          BEGIN SELECT RAISE(ABORT,'Conservar aviso original'); END""")

def _salida(c, ref):
    f=c.execute("SELECT * FROM avisos_aclaracion_city07_v1 WHERE resultado_ref=?",(ref,)).fetchone()
    if not f: raise ErrorCity("AVISO_INEXISTENTE")
    return salida(dict(f))

def _verificar_base(c):
    from entorno_prod import verificar_base
    verificar_base(c)

def _encolar_en_transaccion(c, entrada, ids, ref):
    """Revalida pendiente exacto usando la transacción del llamante."""
    from aclaraciones import coincidente
    if not c.in_transaction:
        raise RuntimeError("TRANSACCION_REQUERIDA")
    _verificar_base(c)
    fila=c.execute("SELECT * FROM v_pendientes_operativos WHERE clave=?",(ref,)).fetchone()
    if not fila:
        raise ErrorCity("PENDIENTE_NO_EXISTE")
    r=coincidente(c,fila,entrada,ids,ref)
    if r is None:
        raise Conflicto("PENDIENTE_INCOMPATIBLE")
    # No incluir texto original, montos, cuentas ni identificadores de chat.
    motivo=MOTIVOS[r["codigo"]]
    linea=f"\nRevisa la línea {r['linea']} del mensaje original." if r["linea"] is not None else ""
    mensaje=("⚠️ City — Solicitud de aclaración\n\nEntorno: ENSAYO_INTEGRACION\n"
             f"Referencia de aclaración: {ids['message_id']}\n"
             f"{motivo}{linea}\n\nNingún movimiento de este mensaje fue contabilizado.\n"
             "La recepción de respuestas aún no está habilitada en esta instalación.")
    if CAPTURA_AUTORIZADA.get() is not None:
        mensaje=(mensaje.rsplit("\n",1)[0]+f"\nPara corregir, envía ACLARAR {ids['message_id']} en la primera línea y el lote completo corregido debajo. No uses /registro en la corrección.")
    t=utc()
    c.execute("""INSERT INTO avisos_aclaracion_city07_v1
        (resultado_ref,plantilla,mensaje,estado,creada_utc,actualizada_utc)
        VALUES (?,?,?,'PENDIENTE',?,?) ON CONFLICT(resultado_ref) DO NOTHING""",
        (ref,PLANTILLA,mensaje,t,t))
    return _salida(c,ref)

def encolar(ruta, entrada):
    ids=validar_entrada(entrada)
    ref=clave(ids)
    with closing(conectar(ruta)) as c, transaccion(c):
        return _encolar_en_transaccion(c,entrada,ids,ref)

def estado(ruta,d):
    campos(d,["resultado_ref"])
    ref=referencia(d["resultado_ref"])
    with closing(conectar(ruta,lectura=True)) as c:
        _verificar_base(c)
        return _salida(c,ref)


def reclamar(ruta,d,*,reloj=None):
    return outbox.reclamar(ruta,d,reloj=reloj,_tabla=TABLA,_guardia=_verificar_base)

def marcar(ruta,d,*,reloj=None):
    return outbox.marcar(ruta,d,reloj=reloj,_tabla=TABLA,_guardia=_verificar_base)
