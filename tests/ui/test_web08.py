"""Pruebas AppTest, opcionales fuera del contenedor (requieren requirements.txt)."""
import os,unittest,secrets
from pathlib import Path
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from servidor_ui_demo import servidor_ui_demo, fotografia
from web08 import cop

ROOT=Path(__file__).resolve().parents[2]/"web"

class Web08(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ctx=servidor_ui_demo()
        cls.r,cls.estado,cls.token,cls.writer,cls.puerto=ctx.__enter__()
        cls.addClassCleanup(ctx.__exit__,None,None,None)
        cls.h=fotografia(cls.r.parent)

    def app(self):
        return AppTest.from_file(str(ROOT/"web08.py"),default_timeout=30).run()
    def bien(self,a):
        self.assertEqual(len(a.exception),0)
        self.assertEqual(len(a.error),0)
    def ir(self,a,p):
        a.radio(key="pagina").set_value(p).run();self.bien(a);return a
    def test_01_dashboard_y_charts(self):
        a=self.app();self.bien(a)
        self.assertEqual(len(a.metric),4)
        self.assertIn("$30.980,81",[x.value for x in a.metric])
        self.assertEqual(len(a.get("plotly_chart")),2)
    def test_02_navegacion_seis_paginas(self):
        a=self.app()
        for p in ["Cuentas","Ingresos y gastos","Movimientos","Tarjetas y obligaciones","Cobertura histórica","Inicio"]:
            self.ir(a,p)
            if p=="Tarjetas y obligaciones":
                self.assertEqual(len(a.metric),4)
            else:self.assertGreaterEqual(len(a.dataframe),1)
    def test_03_pagina_siguiente_anterior(self):
        a=self.ir(self.app(),"Movimientos")
        self.assertEqual(len(a.dataframe[0].value),25)
        a.button(key="mov_next").click().run();self.bien(a)
        self.assertEqual(len(a.dataframe[0].value),10)
        a.button(key="mov_prev").click().run();self.bien(a)
        self.assertEqual(len(a.dataframe[0].value),25)
    def test_04_filtro_texto_y_reset(self):
        a=self.ir(self.app(),"Movimientos")
        a.button(key="mov_next").click().run()
        a.text_input(key="mov_texto").set_value("Microgasto").run();self.bien(a)
        self.assertEqual(len(a.dataframe[0].value),25)
        self.assertTrue(a.button(key="mov_prev").disabled)
        a.button(key="mov_next").click().run();self.bien(a)
        self.assertEqual(len(a.dataframe[0].value),5)
    def test_05_historico_y_cobertura(self):
        a=self.ir(self.app(),"Movimientos")
        a.radio(key="mov_universo").set_value("Histórico bruto").run();self.bien(a)
        self.assertEqual(len(a.dataframe[0].value),7)
        a=self.ir(a,"Cobertura histórica")
        self.assertEqual([x.value for x in a.metric],["5","1","0"])
        self.assertEqual(a.selectbox(key="cob_hist_uso").value,"ANALITICO_BRUTO")
        self.assertEqual(len(a.dataframe[1].value),5)
        self.assertTrue(any(e.label=="Calidad y trazabilidad del histórico" for e in a.expander))
    def test_09_cobertura_filtros_auditoria(self):
        a=self.ir(self.app(),"Cobertura histórica")
        a.selectbox(key="cob_hist_uso").set_value("SOLO_DESCRIPTIVO").run();self.bien(a)
        self.assertEqual(len(a.dataframe[1].value),2)
        self.assertEqual(a.dataframe[1].value.iloc[0]["Uso"],"Solo descriptivo")
        a.selectbox(key="cob_hist_uso").set_value("PENDIENTE").run();self.bien(a)
        self.assertTrue(any("Sin registros" in x.value for x in a.info))
        self.assertEqual(len(a.dataframe),3)
        a.selectbox(key="cob_hist_uso").set_value("Todos").run();self.bien(a)
        self.assertEqual(len(a.dataframe[1].value),7)
        auditoria=a.dataframe[2].value
        self.assertEqual(list(auditoria["Total histórico"]),[5,2,3,4])
        self.assertEqual(list(auditoria["Sin fecha observada (global)"]),[0,0,3,4])
        self.assertEqual(list(auditoria["Con fecha estimada (global)"]),[0,0,0,0])
    def test_10_cobertura_sin_registros_en_periodo(self):
        from datetime import date
        a=self.ir(self.app(),"Cobertura histórica")
        a.date_input(key="cobertura_d").set_value(date(2025,3,1))
        a.date_input(key="cobertura_h").set_value(date(2025,3,31)).run()
        self.bien(a)
        self.assertEqual([x.value for x in a.metric],["0","0","1"])
        self.assertEqual(a.dataframe[0].value.iloc[0]["Cobertura"],"Sin registros agregables")
        self.assertTrue(any("no significa cero" in x.value for x in a.warning))
        self.assertEqual(list(a.dataframe[1].value["Total histórico"]),[5,2,3,4])
    def test_11_cobertura_grafico_no_monetario(self):
        from web08 import chart_cobertura
        meses=[{"desde":"2025-01-04","hasta":"2025-01-31","usos":{"ANALITICO_BRUTO":2}},
               {"desde":"2025-02-01","hasta":"2025-02-09","usos":{"ANALITICO_BRUTO":0}}]
        f=chart_cobertura(meses)
        self.assertEqual(list(f.data[0].y),[2,0])
        self.assertEqual(list(f.data[1].x),["2025-02"])
        self.assertEqual(f.layout.yaxis.tickprefix,"")
    def test_06_nulo_en_fecha_anterior(self):
        from datetime import date
        a=self.ir(self.app(),"Cuentas");a.date_input(key="cuentas_saldo").set_value(date(2025,4,29)).run()
        self.bien(a);self.assertTrue(all(x.value=="No disponible" for x in a.metric))
    def test_07_error_api_y_montos(self):
        self.assertEqual(cop(9007199254740993),"$90.071.992.547.409,93")
        self.assertEqual(cop(-101),"−$1,01")
        self.assertEqual(cop(None),"No disponible")
        with patch.dict(os.environ,{"CITY08_TOKEN_INTEGRACION":secrets.token_hex(32)}):
            a=self.app()
            self.assertEqual(len(a.error),1)
            self.assertEqual(len(a.metric),0)
    def test_08_integridad_tras_ui(self):
        a=self.app();self.ir(a,"Movimientos");self.ir(a,"Cobertura histórica")
        self.assertEqual(fotografia(self.r.parent),self.h)
        self.assertEqual(list(self.estado.iterdir()),[])
