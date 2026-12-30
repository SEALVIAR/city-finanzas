"""Generador exclusivo de ensayo City Web 08.2.1.
No lee Excel, no usa API, no acepta rutas por línea de comandos y nunca reemplaza archivos.
"""
import hashlib
import json
import sys
from contextlib import closing
from pathlib import Path

from city04 import consultas, servicio
from city04.db import conectar, migrar, verificar, transaccion, canon

ROOT = Path(__file__).resolve().parent
NOMBRE_DB = "city08_sintetica.sqlite3"
CORTE = "2025-01-31"
FIN = "2025-03-02"
MARCA = "city08:fixture:v1"
CUENTAS = [
    ("demo_banco", "Banco ficticio", "ACTIVO", "BANCO", 100_000_000),
    ("demo_efectivo", "Efectivo ficticio", "ACTIVO", "EFECTIVO", 10_000_000),
    ("demo_billetera", "Billetera ficticia", "ACTIVO", "BILLETERA", 20_000_000),
    ("demo_cartera", "Préstamos ficticios por cobrar", "ACTIVO", "PRESTAMOS_POR_COBRAR", 10_000_000),
    ("demo_tarjeta", "Tarjeta ficticia", "PASIVO", "TARJETA", 15_000_000),
    ("demo_deuda", "Deuda ficticia", "PASIVO", "DEUDAS_POR_PAGAR", 20_000_000),
]
CATEGORIAS = [
    ("demo_servicio", "Servicios ficticios", "INGRESO"),
    ("demo_interes_i", "Interés recibido ficticio", "INGRESO"),
    ("demo_alimentos", "Alimentación ficticia", "GASTO"),
    ("demo_educacion", "Educación ficticia", "GASTO"),
    ("demo_interes_g", "Interés pagado ficticio", "GASTO"),
]
OBLIGACIONES = [
    {"id": "demo_cobro", "cuenta_id": "demo_cartera", "clase": "POR_COBRAR", "descripcion": "Préstamo ficticio por cobrar"},
    {"id": "demo_pago", "cuenta_id": "demo_deuda", "clase": "POR_PAGAR", "descripcion": "Préstamo ficticio por pagar"},
]

def origen(ref):
    return {"fuente": "MANUAL", "referencia": f"{MARCA}:{ref}", "contenido": {"sintetico": True, "caso": ref}}

def op(dia, tipo, monto, desc, **campos):
    return {"tipo": tipo, "fecha": f"2025-02-{dia:02d}", "descripcion": f"DEMO: {desc}", "importe_centavos": monto, **campos}

def registrar(c, ref, operaciones, nuevas=()):
    return servicio.registrar(c, f"{MARCA}:{ref}", origen=origen(ref),
        operaciones=[dict(o, item=str(i)) for i, o in enumerate(operaciones, 1)],
        nuevas_obligaciones=nuevas)["movimientos"]

def poblar_operativo(c):
    servicio.configurar(c, MARCA+":catalogo",
        cuentas=[dict(id=i, nombre=n, clase=cl, tipo=t) for i,n,cl,t,_ in CUENTAS],
        categorias=[dict(id=i, nombre=n, tipo=t) for i,n,t in CATEGORIAS],
        obligaciones=OBLIGACIONES)
    observado = CORTE+"T23:59:59-05:00"
    verificaciones = [dict(cuenta_id=i, saldo_centavos=v, fecha_observacion=observado,
                          referencia_evidencia=MARCA+":apertura") for i,_,_,_,v in CUENTAS]
    verificaciones += [
        dict(cuenta_id="demo_cartera", obligacion_id="demo_cobro", saldo_centavos=10_000_000,
             fecha_observacion=observado, referencia_evidencia=MARCA+":detalle"),
        dict(cuenta_id="demo_deuda", obligacion_id="demo_pago", saldo_centavos=20_000_000,
             fecha_observacion=observado, referencia_evidencia=MARCA+":detalle"),
    ]
    servicio.abrir(c, MARCA+":apertura", fecha_corte=CORTE, evidencia="APERTURA SINTETICA CIUDAD 08",
                    verificaciones=verificaciones, confirmado=True, origen=origen("apertura"))
    b, e, w, t = "demo_banco", "demo_efectivo", "demo_billetera", "demo_tarjeta"
    ids = registrar(c, "febrero_parte1", [
        op(1, "INGRESO", 30_000_025, "Servicio", destino=b, categoria_id="demo_servicio"),
        op(1, "GASTO", 2_000_010, "Alimentos", origen=e, categoria_id="demo_alimentos"),
        op(2, "TRANSFERENCIA", 10_000_000, "Entre cuentas", origen=b, destino=w),
        op(3, "COMPRA_CREDITO", 6_000_000, "Curso", origen=t, categoria_id="demo_educacion"),
        op(4, "PAGO_TARJETA", 5_000_000, "Abono sin desglose", origen=b, destino=t),
        op(5, "PRESTAMO_OTORGADO", 5_000_000, "Ampliación de préstamo", origen=b, obligacion_id="demo_cobro"),
        op(6, "COBRO_MIXTO", 3_000_000, "Capital más interés", destino=b,
           obligacion_id="demo_cobro", interes_centavos=150_050, categoria_id="demo_interes_i"),
        op(7, "PRESTAMO_RECIBIDO", 8_000_000, "Ampliación de deuda", destino=b, obligacion_id="demo_pago"),
        op(8, "PAGO_MIXTO", 4_000_000, "Capital más interés", origen=b,
           obligacion_id="demo_pago", interes_centavos=250_025, categoria_id="demo_interes_g"),
    ])
    registrar(c, "cuotas", [
        op(9, "CUOTAS", 12_000_000, "Equipo en dos cuotas", origen=t,
           obligacion_id="demo_compra", categoria_id="demo_educacion",
           cuotas=[dict(vencimiento="2025-03-09", principal_centavos=6_000_000, interes_centavos=None),
                   dict(vencimiento="2025-04-09", principal_centavos=6_000_000, interes_centavos=None)])
    ], nuevas=[dict(id="demo_compra", cuenta_id=t, clase="COMPRA_CREDITO",
                   descripcion="Equipo ficticio a cuotas", principal_original=12_000_000, fecha_origen="2025-02-09")])
    ultimos = registrar(c, "febrero_parte2", [
        op(10, "PAGO_TARJETA", 3_000_000, "Abono a compra", origen=b, destino=t, obligacion_id="demo_compra"),
        op(11, "DEVOLUCION", 1_500_000, "Reembolso parcial del curso", destino=t, relacionado_id=ids[3]),
        op(12, "GASTO", 1_000_000, "Gasto a corregir", origen=b, categoria_id="demo_alimentos"),
    ])
    servicio.corregir(c, MARCA+":correccion", origen=origen("correccion"),
        movimiento_id=ultimos[2], motivo="DEMO: corrección de importe", confirmado=True,
        reemplazo=op(12, "GASTO", 800_000, "Gasto corregido", origen=b, categoria_id="demo_alimentos"))
    registrar(c, "ajuste", [op(13, "AJUSTE", 500_000, "Ajuste documentado", destino=e,
                            confirmado=True, sentido="AUMENTA")])
    # Igual fecha y descripción: son 29 hechos distintos por item, no duplicados.
    registrar(c, "paginacion", [op(14, "GASTO", 101, "Microgasto", origen=w) for _ in range(29)])
    registrar(c, "marzo", [dict(tipo="INGRESO", fecha="2025-03-01", descripcion="DEMO: Servicio de marzo",
                                importe_centavos=7_000_075, destino=w, categoria_id="demo_servicio")])
    servicio.guardar_pendiente(c, MARCA+":pendiente", origen=origen("pendiente"),
        propuesta={"tipo": "GASTO", "importe_centavos": None}, motivo="DEMO: dato ausente; no contabilizar")

def poblar_historico(c):
    """Solo para fabricar filas sintéticas de prueba; no es un importador real."""
    # tipo, importe, observada, estimada, uso, mes nominal
    datos = [
        ("INGRESO", 12_000_000, "2024-11-02", None, "ANALITICO_BRUTO", "2024-11"),
        ("GASTO", 4_500_000, "2024-11-05", None, "ANALITICO_BRUTO", "2024-11"),
        ("CARGO_INTERES_COMISION", 50_000, "2024-12-07", None, "ANALITICO_BRUTO", "2024-12"),
        ("INGRESO", 700_000, "2025-02-01", None, "ANALITICO_BRUTO", "2025-02"),
        ("TRANSFERENCIA", 2_000_000, "2024-11-06", None, "SOLO_DESCRIPTIVO", "2024-11"),
        ("GASTO", 12_345, None, "2024-12-15", "PENDIENTE", "2024-12"),
        (None, None, "2024-12-03", None, "PENDIENTE", "2024-12"),
        (None, None, None, None, "EXCLUIDO", "2025-04"),
    ]
    huella = hashlib.sha256(MARCA.encode()).hexdigest()
    with transaccion(c):
        c.execute("INSERT INTO lotes_historial VALUES(?,?,?,?,?)",
                  (MARCA,"1.0","2025-01-31T00:00:00+00:00",canon({"sintetico":True}),huella))
        for j,(tipo,monto,observada,estimada,uso,periodo) in enumerate(datos,1):
            id = f"{MARCA}:hist:{j}"
            estado = "ACEPTADO" if uso in {"ANALITICO_BRUTO","SOLO_DESCRIPTIVO"} else uso
            ref = canon(["DEMO.xlsx", f"DEMO-{periodo}", f"A{j}:D{j}"])
            c.execute("INSERT INTO registros_origen VALUES(?,?,?,?,?,?,?,?,?)",
                (id,MARCA,"EXCEL",ref,huella,canon({"sintetico":True,"fila":j}),
                 "2025-01-31T00:00:00+00:00",estado,"DEMO"))
            c.execute("""INSERT INTO historial_analitico
                (id,registro_origen_id,tipo_confirmado,importe_centavos,moneda,fecha_observada,fecha_estimada,
                 periodo_nominal,descripcion,estado_validacion,motivo,id_hecho_estable)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (id,id,tipo,monto,"COP",observada,estimada,periodo,f"DEMO histórico {j}",estado,"DEMO",
                 id if estado=="ACEPTADO" else None))
            c.execute("INSERT INTO uso_analitico VALUES(?,?,0,?)",(id,uso,int(uso=="ANALITICO_BRUTO")))
            if estado=="PENDIENTE":
                c.execute("INSERT INTO evidencia_documental VALUES(?,?,?,?,?,?)",
                          (id,"DEMO","ACEPTADA_CON_LIMITACION",None,"DEMO: pendiente no agregable",canon({"sintetico":True})))

def crear_fixture(ruta):
    """Crea archivo NUEVO de nombre reservado; si existe, aborta sin conectarse."""
    ruta = Path(ruta)
    if ruta.name != NOMBRE_DB:
        raise ValueError("Solo se permite el nombre reservado de ensayo")
    ruta.parent.mkdir(parents=True, exist_ok=True)
    # El modo exclusivo protege incluso un archivo existente vacío o un enlace.
    with ruta.open("xb"):
        pass
    try:
        with closing(conectar(ruta)) as c:
            migrar(c)
            poblar_operativo(c)
            poblar_historico(c)
            verificar(c)
    except BaseException:
        ruta.unlink(missing_ok=True)
        raise
    return ruta

def resumen_fixture(ruta):
    """Solo lee mediante el módulo City04 existente."""
    with closing(conectar(ruta, lectura=True)) as c:
        c.execute("BEGIN")
        return {
            "entorno": "ENSAYO_SINTETICO", "corte": CORTE,
            "integridad": verificar(c),
            "movimientos_incluida_apertura": c.execute("SELECT count(*) FROM movimientos").fetchone()[0],
            "saldos": consultas.saldos(c, FIN),
            "febrero": consultas.ingresos_gastos(c,"2025-02-01","2025-02-28"),
            "historico": consultas.historial_bruto(c,"2024-11-01","2025-02-28"),
        }

def main():
    if len(sys.argv) != 1:
        raise SystemExit("Uso: python fixture08.py (sin argumentos ni rutas)")
    ensayo = ROOT / "ensayo"
    if ensayo.is_symlink():
        raise SystemExit("ERROR: ensayo no puede ser un enlace simbólico")
    try:
        ruta = crear_fixture(ensayo / NOMBRE_DB)
    except FileExistsError:
        raise SystemExit("ERROR: la base sintética ya existe. No se modificó. Use una extracción nueva para regenerar.")
    print(json.dumps(resumen_fixture(ruta), ensure_ascii=True, indent=2))
    print("FIXTURE_SINTETICA_OK")

if __name__ == "__main__":
    main()
