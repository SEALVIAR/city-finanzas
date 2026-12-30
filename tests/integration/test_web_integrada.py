"""Pruebas de la frontera D153 sobre la misma fixture que el escritor de 07."""
import hashlib, json, os, secrets, shutil, sqlite3, sys, tempfile, unittest, time
from pathlib import Path
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Thread
from http.client import HTTPConnection
from unittest.mock import patch
from datetime import datetime, timezone, timedelta
from city04.db import conectar, verificar
from entorno_prod import huella_logica, escritura_autorizada
from fixture_integracion08 import poblar, configurar_escritor, operar, ORACULO, PERIODO, DESDE, HASTA
from fixture_agente import BOT, CHAT
from contrato08 import INTEGRACION, PRODUCCION, RUTA_WEB_SALUD, RUTA_CONSULTA, HEADER_WEB
from lectura08 import BaseNoDisponible
from lectura_web_prod import lectura_web, salud_web
import api, outbox
from cliente08 import Cliente08, ErrorAPI


class WebIntegrada(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.tmp.cleanup)
        cls.base=poblar(Path(cls.tmp.name)/"fixture.sqlite3")

    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.p=self.root/"city.sqlite3"
        shutil.copyfile(self.base,self.p)
        self.estado=self.root/"estado";configurar_escritor(self.p,self.estado)
        self.pp=patch.dict(os.environ,{"CITY_STATE":str(self.estado),"CITY_WRITE_MOUNT":"1"})
        self.pp.start();self.addCleanup(self.pp.stop)
        self.w=secrets.token_hex(32);self.r=secrets.token_hex(32)
        self.s=api.servidor(self.p,self.w,("127.0.0.1",0),web_token=self.r,web_entorno=INTEGRACION)
        self.h=Thread(target=self.s.serve_forever,daemon=True);self.h.start()
        self.addCleanup(self.cerrar)
        self.cl=Cliente08(self.s.server_port,self.r,entorno=INTEGRACION)

    def cerrar(self):
        self.s.shutdown();self.h.join(5);self.s.server_close()

    def raw(self, method, ruta, pedido=None, *, headers=None, raw=None, puerto=None):
        if headers is None:headers={HEADER_WEB:self.r}
        b=raw if raw is not None else (json.dumps(pedido).encode() if pedido is not None else None)
        headers=dict(headers)
        if b is not None:headers.setdefault("Content-Type","application/json")
        with closing(HTTPConnection("127.0.0.1",puerto or self.s.server_port,timeout=15)) as c:
            c.request(method,ruta,body=b,headers=headers);r=c.getresponse()
            data=r.read()
            return r.status,json.loads(data) if data else None,dict(r.getheaders())

    def q(self,n,**p):return self.cl.consultar(n,**p)["resultado"]

    def fotos(self):
        with closing(conectar(self.p,lectura=True)) as c:
            libro=huella_logica(c)
        archivos={str(p.relative_to(self.root)):hashlib.sha256(p.read_bytes()).hexdigest()
                   for p in self.root.rglob("*") if p.is_file()}
        return libro,archivos

    def test_01_salud_web_y_escritor_distintas(self):
        r=self.cl.salud();self.assertEqual(r["entorno"],INTEGRACION)
        self.assertTrue(r["solo_lectura"]);self.assertEqual(r["corte"],"2025-04-30")
        self.assertEqual(r["fecha_economica"],HASTA)
        s,old,_=self.raw("GET","/health",headers={"X-City-Token":self.w})
        self.assertEqual(s,200);self.assertFalse(old["solo_lectura"])
        self.assertTrue(escritura_autorizada(self.p))

    def test_02_todas_12_consultas(self):
        hist={"desde":"2025-04-01","hasta":"2025-04-30"}
        p=PERIODO
        data={
            "SALDOS":{"hasta":HASTA},"RESUMEN":p,"OBLIGACIONES":{"hasta":HASTA},
            "HISTORICO":hist,"CATALOGOS":{},"DASHBOARD":dict(p,fecha_saldo=HASTA),
            "MOVIMIENTOS":dict(p,limite=25),"HISTORIAL_FILAS":dict(hist,limite=25),
            "SERIES_IG":dict(p,granularidad="DIA",universo="OPERATIVO"),
            "SERIES_PATRIMONIO":dict(p,granularidad="DIA"),"CATEGORIAS_IG":p,"COBERTURA":hist}
        for n,params in data.items():
            with self.subTest(n=n):
                o=self.cl.consultar(n,**params)
                self.assertEqual(o["consulta"],n);self.assertTrue(o["solo_lectura"]);self.assertEqual(o["moneda"],"COP")
        self.assertEqual(len(data),12)

    def test_03_dashboard_centavos_y_cuentas(self):
        d=self.q("DASHBOARD",**PERIODO,fecha_saldo=HASTA)
        self.assertEqual(len(d["saldos"]["cuentas"]),9)
        for k in ("activos_centavos","pasivos_centavos","patrimonio_centavos"):
            self.assertEqual(d["saldos"][k],ORACULO[k]);self.assertIs(type(d["saldos"][k]),int)
        for k in ("ingresos_centavos","gastos_centavos","resultado_neto_centavos"):
            self.assertEqual(d["resumen"][k],ORACULO[k])
        self.assertEqual(d["saldos"]["patrimonio_centavos"],d["saldos"]["activos_centavos"]-d["saldos"]["pasivos_centavos"])

    def test_04_roles_separados_y_sin_escritura(self):
        antes=self.fotos()
        for ruta in ("/v1/captura/procesar","/v1/captura/marcar","/v1/consultas/ejecutar"):
            self.assertEqual(self.raw("POST",ruta,{} )[0],404)
            self.assertEqual(self.raw("POST",ruta,{},headers={"X-City-Token":self.r})[0],401)
            self.assertEqual(self.raw("POST",ruta,{},headers={"X-City-Token":self.w,HEADER_WEB:self.r})[0],401)
        self.assertEqual(self.raw("GET",RUTA_WEB_SALUD,headers={"X-City-Token":self.w})[0],401)
        self.assertEqual(self.raw("GET",RUTA_WEB_SALUD,headers={HEADER_WEB:self.w})[0],401)
        self.assertEqual(self.raw("GET",RUTA_WEB_SALUD,headers={HEADER_WEB:self.r,"X-City-Token":self.w})[0],401)
        self.assertTrue(escritura_autorizada(self.p))
        self.assertEqual(antes,self.fotos())

    def test_05_ausente_erroneo_y_duplicado(self):
        for h in ({},{HEADER_WEB:"x"}, {HEADER_WEB:"0"*64}):
            status,obj,headers=self.raw("GET",RUTA_WEB_SALUD,headers=h)
            self.assertEqual((status,obj),(401,{"error":{"codigo":"NO_AUTORIZADO"}}))
            self.assertEqual(headers["Cache-Control"],"no-store")
        with closing(HTTPConnection("127.0.0.1",self.s.server_port,timeout=10)) as c:
            c.putrequest("GET",RUTA_WEB_SALUD);c.putheader(HEADER_WEB,self.r);c.putheader(HEADER_WEB,self.r);c.endheaders()
            r=c.getresponse();self.assertEqual(r.status,401);r.read()

    def test_06_habilitacion_por_defecto_y_colision(self):
        with self.assertRaises(ValueError):
            api.servidor(self.p,self.w,("127.0.0.1",0),web_token=self.w,web_entorno=INTEGRACION)
        with api.servidor(self.p,self.w,("127.0.0.1",0)) as s:
            t=Thread(target=s.serve_forever,daemon=True);t.start()
            try:
                self.assertEqual(self.raw("GET",RUTA_WEB_SALUD,puerto=s.server_port)[0],404)
                self.assertEqual(self.raw("GET","/health",headers={"X-City-Token":self.w},puerto=s.server_port)[0],200)
            finally:s.shutdown();t.join()

    def test_07_metodo_y_namespace_cerrado(self):
        for verb,path,code in (("POST",RUTA_WEB_SALUD,405),("GET",RUTA_CONSULTA,405),("DELETE",RUTA_CONSULTA,405),
                               ("POST","/v1/web/sql",404),("GET",RUTA_WEB_SALUD+"?x=1",404)):
            self.assertEqual(self.raw(verb,path)[0],code)

    def test_08_solicitudes_malformadas_y_sql(self):
        for b in (b'{"consulta":"CATALOGOS","consulta":"SALDOS","parametros":{}}',b'{"consulta":"CATALOGOS","parametros":NaN}',b'[]',b'\xff',b'{'):
            self.assertEqual(self.raw("POST",RUTA_CONSULTA,raw=b)[0],400)
        self.assertEqual(self.raw("POST",RUTA_CONSULTA,raw=b"x"*8193)[0],413)
        for d in ({"consulta":"SQL","parametros":{}},{"consulta":"CATALOGOS","parametros":{"sql":"DELETE"}},
                  {"consulta":"SALDOS","parametros":{"hasta":"2025-05-06"}},
                  {"consulta":"MOVIMIENTOS","parametros":dict(PERIODO,limite=1000)}):
            self.assertEqual(self.raw("POST",RUTA_CONSULTA,d)[0],400)

    def test_09_sin_apertura_transferencia_ni_pago_como_ig(self):
        r=self.q("MOVIMIENTOS",**PERIODO,limite=100)
        self.assertEqual(r["total"],ORACULO["n_movimientos"])
        self.assertFalse(any(f["tipo"]=="APERTURA" for f in r["filas"]))
        for f in (x for x in r["filas"] if x["tipo"] in ("TRANSFERENCIA","PAGO_TARJETA")):
            self.assertIsNone(f["ingresos_centavos"]);self.assertIsNone(f["gastos_centavos"])
        self.assertEqual(self.q("MOVIMIENTOS",**PERIODO,texto="Microgasto")["total"],30)

    def test_10_series_y_categorias(self):
        serie=self.q("SERIES_IG",**PERIODO,granularidad="DIA",universo="OPERATIVO")
        c=self.q("CATEGORIAS_IG",**PERIODO)
        for k in ("ingresos_centavos","gastos_centavos"):
            self.assertEqual(sum(p[k] for p in serie["puntos"]),ORACULO[k])
            self.assertEqual(sum(p[k] for p in c["categorias"]),ORACULO[k])
        self.assertEqual(self.q("SERIES_PATRIMONIO",**PERIODO,granularidad="MES")["puntos"][-1]["patrimonio_centavos"],ORACULO["patrimonio_centavos"])

    def test_11_historico_y_cobertura_sin_mezclar(self):
        p={"desde":"2025-04-01","hasta":"2025-04-30"}
        h=self.q("HISTORICO",**p);self.assertEqual(h["ingresos_centavos"],500);self.assertFalse(h["completitud_certificada"])
        R=self.q("COBERTURA",**p)
        self.assertEqual(R["usos_globales"],{"ANALITICO_BRUTO":5,"SOLO_DESCRIPTIVO":2,"PENDIENTE":3,"EXCLUIDO":4})
        x=self.q("HISTORIAL_FILAS",**p,uso="ANALITICO_BRUTO",limite=10)
        self.assertEqual(x["total"],5);self.assertNotIn("contenido_original",x["filas"][0])
        self.assertIsNone(self.q("RESUMEN",**p)["ingresos_centavos"])
        self.assertIsNone(self.q("HISTORICO",desde="2025-03-01",hasta="2025-03-31")["ingresos_centavos"])

    def test_12_paginacion_y_cursor_obsoleto(self):
        m=self.q("MOVIMIENTOS",**PERIODO,limite=25)
        r=self.q("MOVIMIENTOS",**PERIODO,limite=25,cursor=m["cursor_siguiente"])
        self.assertEqual(len(r["filas"]),10)
        self.assertEqual(len({f["id"] for f in m["filas"]+r["filas"]}),35)
        with closing(conectar(self.p)) as c:operar(c,"cursor",[{"tipo":"GASTO","importe_centavos":1,"descripcion":"DEMO cursor","origen":"demo_efectivo"}])
        with self.assertRaises(ErrorAPI) as e:self.q("MOVIMIENTOS",**PERIODO,limite=25,cursor=m["cursor_siguiente"])
        self.assertEqual((e.exception.status,e.exception.codigo),(409,"CURSOR_OBSOLETO"))

    def test_13_no_escribe_libro_ni_lateral(self):
        antes=self.fotos()
        self.test_02_todas_12_consultas()
        self.cl.salud()
        self.assertEqual(antes,self.fotos())

    def test_14_query_only_y_guardias(self):
        with lectura_web(self.p,INTEGRACION) as c:
            self.assertEqual(c.execute("PRAGMA query_only").fetchone()[0],1)
            with self.assertRaises(sqlite3.OperationalError):c.execute("CREATE TABLE no_debe_existir(x)")
        with self.assertRaises(BaseNoDisponible):salud_web(self.p,PRODUCCION)
        with self.assertRaises(ValueError):api.servidor(self.p,self.w,("127.0.0.1",0),web_token=self.r,web_entorno=PRODUCCION)
        vacia=self.root/"vacia.sqlite3";sqlite3.connect(vacia).close()
        with self.assertRaises(BaseNoDisponible):salud_web(vacia,INTEGRACION)

    def test_15_concurrencia_snapshot_escritor(self):
        b=Barrier(4,timeout=10)
        antes=(ORACULO["patrimonio_centavos"],ORACULO["resultado_neto_centavos"])
        despues=(antes[0]-101,antes[1]-101)
        def foto():
            d=self.q("DASHBOARD",**PERIODO,fecha_saldo=HASTA)
            return (d["saldos"]["patrimonio_centavos"],d["resumen"]["resultado_neto_centavos"])
        def lector():
            b.wait()
            for _ in range(5):
                for intento in range(80):
                    try:
                        self.assertIn(foto(),(antes,despues));break
                    except ErrorAPI as e:
                        if (e.status,e.codigo)!=(503,"LECTOR_OCUPADO"):raise
                        time.sleep(.025)
                else:self.fail("LECTOR_NO_RECUPERADO")
        def escritor():
            b.wait()
            with closing(conectar(self.p)) as c:operar(c,"concurrencia",[{"tipo":"GASTO","importe_centavos":101,"descripcion":"DEMO paralelo","origen":"demo_efectivo"}])
        self.assertEqual(foto(),antes)
        with ThreadPoolExecutor(max_workers=4) as pool:
            fs=[pool.submit(lector) for _ in range(3)]+[pool.submit(escritor)]
            for f in fs:f.result(timeout=30)
        self.assertEqual(foto(),despues)
        with closing(conectar(self.p,lectura=True)) as c:self.assertTrue(verificar(c))

    def test_16_escritor_real_sintetico_preservado(self):
        # Ruta de captura original, sólo sobre fixture de esta prueba.
        antes=self.fotos()
        t=outbox.utc(datetime(2025,5,2,12,0,tzinfo=timezone.utc))
        e={"bot_id":BOT,"chat_id":CHAT,"sender_id":CHAT,"update_id":"99123","message_id":"99123",
           "tipo_update":"message","texto_original_json":json.dumps("GASTO | 100 | demo_efectivo | DEMO captura"),
           "fecha_mensaje_utc":t,"fecha_recepcion_utc":t}
        status,r,_=self.raw("POST","/v1/captura/procesar",e,headers={"X-City-Token":self.w})
        self.assertEqual(status,200);self.assertEqual(r["resultado"],"CONTABILIZADO")
        self.assertNotEqual(antes,self.fotos())
        self.assertEqual(r["entrega"],"RECLAMADA")
        marcado={k:r[k] for k in ("entrada_ref","resultado_ref","lease_id")}|{"tipo":"ENVIADA","telegram_message_id":"99124"}
        status,m,_=self.raw("POST","/v1/captura/marcar",marcado,headers={"X-City-Token":self.w})
        self.assertEqual(status,200)
        despues=self.fotos()
        rep=self.raw("POST","/v1/captura/procesar",e,headers={"X-City-Token":self.w})[1]
        self.assertEqual(rep,m)
        self.assertEqual(despues,self.fotos())
        self.assertTrue(self.cl.salud()["solo_lectura"])

    def test_17_cliente_no_mezcla_entornos(self):
        with self.assertRaises(ValueError):Cliente08(self.s.server_port,self.r,entorno=PRODUCCION)
        with self.assertRaises(ValueError):Cliente08(8080,self.r,host="backend-prod",entorno=INTEGRACION)
        with self.assertRaises(ErrorAPI):Cliente08(self.s.server_port,self.r).salud()

    def test_18_error_base_no_revela_datos(self):
        self.p.rename(self.root/"desconectada.sqlite3")
        s,r,_=self.raw("GET",RUTA_WEB_SALUD)
        self.assertEqual((s,r),(503,{"error":{"codigo":"BASE_WEB_NO_DISPONIBLE"}}))


    def test_19_cota_lectores_no_bloquea_escritor(self):
        from threading import Event
        from web_http08 import ejecutar_web
        listo=Barrier(3,timeout=10);terminar=Event()
        def lento(*args):
            listo.wait()
            if not terminar.wait(10):raise RuntimeError("TIMEOUT_PRUEBA")
            return ejecutar_web(*args)
        with patch("web_http08.ejecutar_web",side_effect=lento):
            with ThreadPoolExecutor(max_workers=2) as pool:
                fs=[pool.submit(self.q,"CATALOGOS") for _ in range(2)]
                try:
                    listo.wait()
                    self.assertEqual(self.raw("GET",RUTA_WEB_SALUD)[0],503)
                    self.assertEqual(self.raw("GET","/health",headers={"X-City-Token":self.w})[0],200)
                finally:terminar.set()
                for f in fs:self.assertIn("cuentas",f.result(timeout=15))
        self.assertTrue(self.cl.salud()["solo_lectura"])

    def test_20_verificador_solo_con_fixture(self):
        from verificar_consultas_demo import verificar_consultas
        antes=self.fotos()
        verificar_consultas(self.cl)
        self.assertEqual(antes,self.fotos())
