"""AppTest sobre el adaptador integrado de 07; no usa datos reales."""
import os,secrets,unittest
from pathlib import Path
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from datetime import date
from servidor_ui_demo import servidor_ui_demo,fotografia
from web08 import cliente,cop

ROOT=Path(__file__).resolve().parents[2]/"web"

class WebIntegracionUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ctx=servidor_ui_demo()
        cls.r,cls.estado,cls.token,cls.writer,cls.puerto=ctx.__enter__()
        cls.addClassCleanup(ctx.__exit__,None,None,None)
        cls.h=fotografia(cls.r.parent)

    def app(self):
        return AppTest.from_file(str(ROOT/"web08.py"),default_timeout=30).run()

    def test_01_entorno_integracion_y_fechas(self):
        with patch.dict(os.environ,{"CITY08_MODO":"LOCAL_INTEGRACION","CITY08_TOKEN_INTEGRACION":self.token,
                                     "CITY08_PUERTO_API":str(self.puerto)}):
            a=self.app()
            self.assertEqual(len(a.exception),0);self.assertEqual(len(a.error),0)
            self.assertEqual(a.date_input(key="inicio_d").value,date(2025,5,1))
            self.assertEqual(a.date_input(key="inicio_h").value,date(2025,5,5))
            self.assertIn("$30.980,81",[m.value for m in a.metric])
            self.assertTrue(any("ENSAYO INTEGRACIÓN" in i.value for i in a.info))
            for p in ("Cuentas","Ingresos y gastos","Movimientos","Tarjetas y obligaciones","Cobertura histórica"):
                a.radio(key="pagina").set_value(p).run()
                self.assertEqual(len(a.exception),0);self.assertEqual(len(a.error),0)
            self.assertEqual(a.metric[0].value,"5")

    def test_02_error_no_muestra_importes(self):
        with patch.dict(os.environ,{"CITY08_MODO":"LOCAL_INTEGRACION","CITY08_TOKEN_INTEGRACION":secrets.token_hex(32),
                                     "CITY08_PUERTO_API":str(self.puerto)}):
            a=self.app()
            self.assertEqual(len(a.metric),0);self.assertEqual(len(a.error),1)

    def test_03_modo_explicito_sin_produccion(self):
        for modo in ("","LOCAL","DOCKER_PRODUCCION","DOCKER_INTEGRACION","DOCKER_ENSAYO"):
            with self.subTest(modo=modo),patch.dict(os.environ,{"CITY08_MODO":modo}):
                with patch("web08.Cliente08") as crear:
                    with self.assertRaises(ValueError):cliente()
                    crear.assert_not_called()
                a=self.app()
                self.assertEqual(len(a.metric),0)
                self.assertEqual(len(a.error),1)
                self.assertTrue(any("ENTORNO NO CONFIGURADO" in i.value for i in a.info))
        self.assertEqual(fotografia(self.r.parent),self.h)

    def test_04_configuracion_sin_fallback(self):
        for variable in ("CITY08_MODO","CITY08_TOKEN_INTEGRACION","CITY08_PUERTO_API"):
            with self.subTest(variable=variable),patch.dict(os.environ):
                os.environ.pop(variable,None)
                with patch("web08.Cliente08") as crear:
                    with self.assertRaises((ValueError,KeyError)):cliente()
                    crear.assert_not_called()
                a=self.app()
                self.assertEqual(len(a.metric),0)
                self.assertEqual(len(a.error),1)

    def test_05_token_escritor_rechazado(self):
        with patch.dict(os.environ,{"CITY08_TOKEN_INTEGRACION":self.writer}):
            a=self.app()
            self.assertEqual(len(a.metric),0);self.assertEqual(len(a.error),1)
            self.assertNotIn(self.writer,a.error[0].value)
            self.assertIn("NO_AUTORIZADO",a.error[0].value)
        self.assertEqual(fotografia(self.r.parent),self.h)

    def test_06_host_fijo_y_montos_exactos(self):
        with patch.dict(os.environ,{"CITY08_HOST":"example.invalid"}):
            cl=cliente()
            self.assertEqual(cl.host,"127.0.0.1")
            self.assertEqual(cl.puerto,self.puerto)
            self.assertEqual(cl.header,"X-City-Web-Token")
        for v in (True,1.25,"100"):
            with self.subTest(v=v),self.assertRaises(ValueError):cop(v)

    def test_07_rechazo_puerto_invalido(self):
        for v in ("0","65536","a"):
            with self.subTest(v=v),patch.dict(os.environ,{"CITY08_PUERTO_API":v}):
                with self.assertRaises(ValueError):cliente()
        self.assertEqual(fotografia(self.r.parent),self.h)
