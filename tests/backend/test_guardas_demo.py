"""Pruebas negativas nuevas: ninguna consulta real ni red externa."""
import os, json, tempfile, shutil, unittest, threading, http.client
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
from city04.db import conectar, ErrorCity, canon
from entorno_prod import PERFIL, verificar_base, marca, escritura_autorizada, autorizacion_path
from perfil import cargar, validar
from fixture_agente import fixture
import api, captura08, ia10, operar_demo

ROOT=Path(__file__).resolve().parents[2]
class GuardasDemo(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d=Path(self.tmp.name);self.r=self.d/"demo.sqlite3";fixture(self.r)
        p=patch.dict(os.environ,{"CITY_STATE":str(self.d),"CITY_WRITE_MOUNT":"0"})
        p.start();self.addCleanup(p.stop)
    def perfil(self):
        return json.loads((ROOT/"config/demo.example.json").read_text(encoding="utf-8"))
    def test_perfil_ausente(self):
        with patch.dict(os.environ,{"CITY_PROFILE":""}):
            with self.assertRaisesRegex(ErrorCity,"PERFIL_DEMO_REQUERIDO"):cargar()
    def test_perfil_prod_y_campos_extra(self):
        for cambios in ({"modo":"PRODUCCION"},{"secreto":"ficticio"},{"cuentas":{}},{"historico":{}},{"fecha_economica":"2025-01-01"}):
            with self.subTest(cambios=cambios),self.assertRaises(ErrorCity):validar(self.perfil()|cambios)
    def test_perfil_duplicado(self):
        p=self.d/"perfil.json";p.write_text('{"modo":"DEMO","modo":"DEMO"}')
        with self.assertRaises(ErrorCity):cargar(p)
    def test_perfil_congelado(self):
        with self.assertRaises(TypeError):PERFIL.catalogo["demo_falso"]=("ACTIVO","BANCO")
    def test_base_con_migracion_version_incorrecta(self):
        with closing(conectar(self.r)) as c:
            c.execute("PRAGMA user_version=2")
            with self.assertRaisesRegex(ErrorCity,"MIGRACIONES_NO_COINCIDEN"):verificar_base(c)
    def test_perfil_de_otra_base(self):
        d=self.perfil();d["historico"]["EXCLUIDO"]+=1
        with patch("entorno_prod.PERFIL",validar(d)),closing(conectar(self.r,lectura=True)) as c:
            with self.assertRaisesRegex(ErrorCity,"MARCA_DEMO_NO_COINCIDE"):verificar_base(c)
    def test_autorizacion_no_transferible(self):
        captura08.configurar(self.r,"123456789","123456788",PERFIL.desde09)
        ia10.configurar(self.r,PERFIL.desde09,"a"*64)
        os.environ["CITY_WRITE_MOUNT"]="1"
        p=autorizacion_path(self.r)
        self.assertFalse(escritura_autorizada(self.r))
        p.write_text(canon({"autorizacion":"0"*64}))
        self.assertFalse(escritura_autorizada(self.r))
        p.write_text(canon({"autorizacion":marca(self.r)}))
        self.assertTrue(escritura_autorizada(self.r))
        otro=self.d/"otro.sqlite3";shutil.copyfile(self.r,otro)
        self.assertFalse(escritura_autorizada(otro))
        os.environ["CITY_WRITE_MOUNT"]="0"
        self.assertFalse(escritura_autorizada(self.r))
    def test_respaldo_misma_base(self):
        with self.assertRaisesRegex(ErrorCity,"RESPALDO_DEMO_NO_INDEPENDIENTE"):operar_demo.previa(self.r,self.r)
    def test_captura_identidad_no_admitida(self):
        with self.assertRaises(ErrorCity):captura08.configurar(self.r,"111","222",PERFIL.desde09)
        self.assertFalse(captura08.config_path(self.r).exists())
    def test_ia_red_bloqueada_y_json_duplicado(self):
        with self.assertRaisesRegex(ErrorCity,"IA_DESHABILITADA_DEMO"):ia10.http("/api/tags")
        with patch("ia10.modelo_digest",return_value="a"*64),patch("ia10.http",return_value={"done":True,"done_reason":"stop","model":ia10.MODELO,"message":{"content":'{"a":1,"a":2}'}}):
            with self.assertRaisesRegex(ValueError,"JSON_DUPLICADO"):ia10.inferir("demo","a"*64)
    def test_ia_alias_con_separadores(self):
        raw={"estado":"PROPUESTA","items":[{"tipo":"GASTO","monto_texto":"1200","origen":"demo_banco_b","destino":"","obligacion":"","descripcion":"cafe"}]}
        for s in ("demo_banco_b crédito","demo_banco_b_credito"):
            with self.subTest(s=s),self.assertRaises(ValueError):ia10.estructurar("gaste 1200 en cafe con "+s,raw,PERFIL.fecha_economica)
    def test_http_duplicado_y_bind_externo(self):
        with self.assertRaisesRegex(ValueError,"BIND_DEMO_SOLO_LOOPBACK"):api.servidor(self.r,"a"*64,("0.0.0.0",0))
        with api.servidor(self.r,"a"*64,("127.0.0.1",0)) as server:
            th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
            c=http.client.HTTPConnection("127.0.0.1",server.server_address[1],timeout=5)
            try:
                c.putrequest("GET","/health");c.putheader("X-City-Token","a"*64);c.putheader("X-City-Token","b"*64);c.endheaders()
                r=c.getresponse();self.assertEqual(r.status,401);r.read()
            finally:c.close();server.shutdown();th.join()
