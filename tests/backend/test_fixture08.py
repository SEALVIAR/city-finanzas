import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from city04 import consultas
from city04.db import conectar, verificar
from fixture08 import crear_fixture, resumen_fixture, NOMBRE_DB, CORTE, FIN, ROOT

E = json.loads((ROOT / "esperado08.json").read_text(encoding="utf-8"))

class Fixture08(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.ruta = crear_fixture(Path(cls.temp.name) / NOMBRE_DB)

    def setUp(self):
        self.c = conectar(self.ruta, lectura=True)
        self.addCleanup(self.c.close)

    def comparo(self, actual, esperado, campos):
        for campo in campos:
            self.assertEqual(actual[campo], esperado[campo], campo)
            self.assertIs(type(actual[campo]), int, campo)

    def test_01_integridad_y_tres_migraciones(self):
        self.assertTrue(verificar(self.c))
        self.assertEqual(self.c.execute("PRAGMA user_version").fetchone()[0], 3)
        self.assertEqual(consultas.corte(self.c), CORTE)

    def test_02_apertura(self):
        self.comparo(consultas.saldos(self.c,CORTE), E["apertura"], E["apertura"].keys())

    def test_03_antes_de_corte_null(self):
        r = consultas.saldos(self.c,"2025-01-30")
        self.assertIsNone(r["patrimonio_centavos"])
        self.assertTrue(all(a["saldo_centavos"] is None for a in r["cuentas"]))
        r = consultas.ingresos_gastos(self.c,"2025-01-01",CORTE)
        self.assertEqual(r["estado"],"SIN_COBERTURA_OPERATIVA")
        self.assertIsNone(r["ingresos_centavos"])
        self.assertIsNone(r["gastos_centavos"])
        self.assertIsNone(r["n"])

    def test_04_febrero_saldos_y_patrimonio(self):
        r = consultas.saldos(self.c,"2025-02-28")
        self.comparo(r,E["febrero"],E["apertura"].keys())
        self.assertEqual({a["id"]:a["saldo_centavos"] for a in r["cuentas"]}, E["febrero"]["cuentas_centavos"])

    def test_05_febrero_ingresos_gastos(self):
        r = consultas.ingresos_gastos(self.c,"2025-02-01","2025-02-28")
        self.comparo(r,E["febrero"],["ingresos_centavos","gastos_centavos","n"])
        self.assertEqual(r["ingresos_centavos"]-r["gastos_centavos"],E["febrero"]["resultado_neto_centavos"])

    def test_06_interseccion_corte(self):
        r = consultas.ingresos_gastos(self.c,CORTE,"2025-02-28")
        self.assertEqual(r["estado"],"PARCIAL_POR_CORTE")
        self.comparo(r,E["febrero"],["ingresos_centavos","gastos_centavos","n"])

    def test_07_dia_sin_actividad_registrada(self):
        r = consultas.ingresos_gastos(self.c,"2025-02-16","2025-02-16")
        self.assertEqual(r["estado"],"REGISTRADO_OPERATIVO_NO_CERTIFICA_COMPLETITUD")
        self.assertEqual([r["ingresos_centavos"],r["gastos_centavos"],r["n"]],[0,0,0])

    def test_08_marzo(self):
        self.comparo(consultas.ingresos_gastos(self.c,"2025-03-01",FIN),E["marzo"],["ingresos_centavos","gastos_centavos","n"])
        self.comparo(consultas.saldos(self.c,FIN),E["marzo"],E["apertura"].keys())

    def test_09_obligaciones_sin_doble_conteo(self):
        o = consultas.obligaciones(self.c,FIN)
        self.assertEqual({x["id"]:x["saldo_centavos"] for x in o["obligaciones"]},E["obligaciones_centavos"])
        self.assertEqual({x["cuenta_id"]:x["saldo_sin_desglose_centavos"] for x in o["diferencias"]},E["sin_desglose_centavos"])
        compra = next(x for x in o["obligaciones"] if x["id"]=="demo_compra")
        self.assertEqual([q["principal_centavos"] for q in compra["calendario"]],[6_000_000,6_000_000])
        self.assertTrue(all(q["interes_centavos"] is None for q in compra["calendario"]))

    def test_10_historico_separado_y_solapamiento(self):
        r = consultas.historial_bruto(self.c,"2024-11-01","2025-02-28")
        self.comparo(r,E["historia"],["ingresos_centavos","gastos_centavos","n"])
        self.assertTrue(r["solapamiento_periodo_operativo"])
        self.assertFalse(r["completitud_certificada"])
        vacio = consultas.historial_bruto(self.c,"2025-01-01","2025-01-31")
        self.assertEqual(vacio["estado"],"SIN_OBSERVACIONES_AGREGABLES")
        self.assertIsNone(vacio["ingresos_centavos"])
        self.assertIsNone(vacio["gastos_centavos"])

    def test_11_usos_y_pendientes_no_agregados(self):
        usos=dict(self.c.execute("SELECT uso_analitico,count(*) FROM uso_analitico GROUP BY uso_analitico"))
        self.assertEqual(usos,E["historia"]["usos"])
        self.assertEqual(self.c.execute("SELECT count(*) FROM evidencia_documental").fetchone()[0],2)
        self.assertEqual(self.c.execute("SELECT count(*) FROM v_pendientes_operativos WHERE estado_actual='PENDIENTE'").fetchone()[0], E["pendientes_operativos"])

    def test_12_movimientos_y_reversion(self):
        self.assertEqual(self.c.execute("SELECT count(*) FROM movimientos").fetchone()[0],E["movimientos_incluida_apertura"])
        self.assertEqual(self.c.execute("SELECT count(*) FROM movimientos WHERE tipo<>'APERTURA'").fetchone()[0],E["movimientos_operativos_sin_apertura"])
        r = self.c.execute("SELECT revierte_id FROM movimientos WHERE tipo='REVERSION'").fetchone()
        self.assertIsNotNone(r[0])
        self.assertEqual(self.c.execute("SELECT count(*) FROM movimientos WHERE reemplaza_id=?",(r[0],)).fetchone()[0],1)

    def test_13_datos_para_paginacion(self):
        r=self.c.execute("SELECT count(*),count(DISTINCT id) FROM movimientos WHERE descripcion='DEMO: Microgasto'").fetchone()
        self.assertEqual(tuple(r),(E["microgastos"],E["microgastos"]))

    def test_14_solo_lectura_y_bytes_intactos(self):
        h = hashlib.sha256(self.ruta.read_bytes()).hexdigest()
        self.assertEqual(self.c.execute("PRAGMA query_only").fetchone()[0],1)
        for sql in ("CREATE TABLE prohibida(x)","DELETE FROM movimientos","UPDATE cuentas SET nombre='no'"):
            with self.assertRaises(sqlite3.OperationalError):
                self.c.execute(sql)
        # Incluso al desactivar query_only sigue vigente mode=ro.
        self.c.execute("PRAGMA query_only=OFF")
        with self.assertRaises(sqlite3.OperationalError):
            self.c.execute("CREATE TABLE prohibida(x)")
        self.c.execute("PRAGMA query_only=ON")
        resumen_fixture(self.ruta)
        self.assertEqual(hashlib.sha256(self.ruta.read_bytes()).hexdigest(),h)

    def test_15_no_sobrescribe_existentes(self):
        h = hashlib.sha256(self.ruta.read_bytes()).hexdigest()
        with self.assertRaises(FileExistsError):
            crear_fixture(self.ruta)
        self.assertEqual(hashlib.sha256(self.ruta.read_bytes()).hexdigest(),h)
        with self.assertRaises(ValueError):
            crear_fixture(Path(self.temp.name)/"city.sqlite3")

    def test_16_reproducibilidad_financiera(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = crear_fixture(Path(tmp)/NOMBRE_DB)
            self.assertEqual(resumen_fixture(self.ruta),resumen_fixture(ruta))
            with closing(conectar(ruta,lectura=True)) as c:
                sql = "SELECT id,tipo,fecha,descripcion,revierte_id,reemplaza_id FROM movimientos ORDER BY id"
                self.assertEqual(list(map(tuple,self.c.execute(sql))),list(map(tuple,c.execute(sql))))
                sql = "SELECT * FROM efectos ORDER BY movimiento_id,linea"
                self.assertEqual(list(map(tuple,self.c.execute(sql))),list(map(tuple,c.execute(sql))))

if __name__ == "__main__":
    unittest.main()
