"""Regresiones de la adaptación. Sólo bases sintéticas temporales."""
import json,os,shutil,tempfile,threading,unittest
from pathlib import Path
from contextlib import closing
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from city04.db import conectar,migrar,verificar,transaccion,canon,ErrorCity
from city04 import servicio
from entorno_prod import CATALOGO,verificar_base,huella_logica,marca,autorizacion_path,PERFIL,MARCA_HISTORIAL,MARCA_APERTURA
import captura08,ia10,registro,outbox,avisos_aclaracion,api
BOT,CHAT="123456789","123456788"
T=datetime(2025,5,2,12,0,tzinfo=timezone.utc)

from fixture_agente import fixture

class AgenteDemo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=tempfile.TemporaryDirectory()
        cls.base=Path(cls.root.name)/"fixture.sqlite3";fixture(cls.base)
    @classmethod
    def tearDownClass(cls):cls.root.cleanup()
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.r=Path(self.tmp.name)/"city.sqlite3";shutil.copyfile(self.base,self.r)
        p=patch.dict(os.environ,{"CITY_STATE":self.tmp.name,"CITY_WRITE_MOUNT":"0"});p.start();self.addCleanup(p.stop)
        self.i=100
        captura08.configurar(self.r,BOT,CHAT,outbox.utc(T))
        ia10.configurar(self.r,outbox.utc(T),"a"*64)
        with closing(conectar(self.r)) as c:
            registro.inicializar_adaptador(c);outbox.inicializar(c);avisos_aclaracion.inicializar(c)
    def foto(self):
        with closing(conectar(self.r,lectura=True)) as c:return huella_logica(c)
    def e(self,txt,**kw):
        self.i+=1;ts=outbox.utc(T+timedelta(seconds=self.i))
        return dict(bot_id=BOT,chat_id=CHAT,sender_id=CHAT,update_id=str(self.i),message_id=str(self.i),tipo_update="message",texto_original_json=json.dumps(txt,ensure_ascii=False),fecha_mensaje_utc=ts,fecha_recepcion_utc=ts,**kw)
    def enviar(self,e,marcar=True):
        r=captura08.procesar(self.r,e,reloj=T+timedelta(minutes=10))
        if marcar and r["entrega"]=="RECLAMADA":
            r=captura08.marcar(self.r,{k:r[k] for k in ("entrada_ref","resultado_ref","lease_id")}|{"tipo":"ENVIADA","telegram_message_id":str(8000+int(e["update_id"]))},reloj=T+timedelta(minutes=10))
        return r
    def test_basicos_lote_y_repeticion(self):
        e=self.e("/registro\nGASTO | 1200 | demo_billetera_a | cafe\nINGRESO | 2000 | demo_banco_a | venta\nTRANSFERENCIA | 200 | demo_banco_a | demo_efectivo | Retiro")
        r=self.enviar(e);self.assertEqual((r["resultado"],r["movimientos"]),("CONTABILIZADO",3))
        b=self.foto();self.assertEqual(self.enviar(e),r);self.assertEqual(self.foto(),b)
        with closing(conectar(self.r,lectura=True)) as c:verificar(c)
    def test_rechazo_cuenta_generica_y_resolucion(self):
        e=self.e("GASTO | 100 | banco | comida")
        r=self.enviar(e);self.assertEqual(r["resultado"],"REQUIERE_ACLARACION")
        r=self.enviar(self.e("ACLARAR "+e["message_id"]+"\nGASTO | 100 | demo_billetera_b | comida"))
        self.assertEqual((r["resultado"],r["movimientos"]),("CONTABILIZADO",1))
    def test_7_avanzadas_y_regla_atomica(self):
        r=self.enviar(self.e("/avanzado\nCOMPRA_CREDITO | 10000 | demo_tarjeta_b | Compra\nPAGO_TARJETA | 3000 | demo_banco_a | demo_tarjeta_b | Pago\nPRESTAMO_OTORGADO | 10000 | demo_billetera_a | pc-demo | Prestamo\nPRESTAMO_RECIBIDO | 8000 | demo_billetera_a | pp-demo | Deuda\nCOBRO_MIXTO | 2000 | 400 | demo_billetera_a | pc-demo | Cobro\nPAGO_MIXTO | 1000 | 200 | demo_billetera_a | pp-demo | Abono\nGASTO | 100 | demo_efectivo | Cafe"))
        self.assertEqual((r["resultado"],r["movimientos"]),("CONTABILIZADO",7))
        with closing(conectar(self.r,lectura=True)) as c:
            n=c.execute("SELECT count(*) FROM movimientos").fetchone()[0]
        r=self.enviar(self.e("/avanzado\nCOMPRA_CREDITO | 100 | demo_tarjeta_a | No persistir\nCOBRO_PRINCIPAL | 99999 | demo_banco_a | pc-demo | Exceso"))
        self.assertEqual(r["resultado"],"OPERACION_RECHAZADA")
        with closing(conectar(self.r,lectura=True)) as c:self.assertEqual(c.execute("SELECT count(*) FROM movimientos").fetchone()[0],n);verificar(c)
    def test_devolucion_y_correccion(self):
        self.enviar(self.e("/avanzado\nCOMPRA_CREDITO | 10000 | demo_tarjeta_a | Compra"))
        self.enviar(self.e("GASTO | 1200 | demo_efectivo | Cafe"))
        with closing(conectar(self.r,lectura=True)) as c:
            cc=c.execute("SELECT id FROM movimientos WHERE tipo='COMPRA_CREDITO'").fetchone()[0]
            g=c.execute("SELECT id FROM movimientos WHERE tipo='GASTO'").fetchone()[0]
        self.assertEqual(self.enviar(self.e("/avanzado\nDEVOLUCION | 2000 | demo_tarjeta_a | "+cc+" | Devolucion"))["movimientos"],1)
        self.assertEqual(self.enviar(self.e("/avanzado\nCORREGIR | "+g+" | CONFIRMO | Ajuste\nGASTO | 900 | demo_billetera_a | Cafe"))["movimientos"],2)
    def test_ia_propuesta_confirmacion_y_cancelacion(self):
        raw={"estado":"PROPUESTA","items":[{"tipo":"GASTO","monto_texto":"1200","origen":"demo_billetera_a","destino":"","obligacion":"","descripcion":"cafe"}]}
        b=self.foto();e=self.e("/ia Hoy gaste 1200 en cafe con demo_billetera_a")
        with patch("ia10.inferir",return_value=raw):r=self.enviar(e)
        self.assertEqual(r["resultado"],"IA_PROPUESTA");self.assertEqual(self.foto(),b)
        code=r["entrada_ref"].split(":")[-1][:24]
        r=self.enviar(self.e("/confirmar "+code));self.assertEqual(r["movimientos"],1)
        b=self.foto()
        self.assertEqual(self.enviar(self.e("/confirmar "+code))["codigo"],"IA_PROPUESTA_YA_DECIDIDA");self.assertEqual(self.foto(),b)
        with patch("ia10.inferir",return_value=raw):r=self.enviar(self.e("/ia Hoy gaste 1200 en cafe con demo_billetera_a"))
        b=self.foto()
        self.assertEqual(self.enviar(self.e("/cancelar "+r["entrada_ref"].split(":")[-1][:24]))["resultado"],"IA_CANCELADA");self.assertEqual(self.foto(),b)
    def boton(self,data,mid):
        e=self.e({"callback_id":"click-"+str(self.i+1),"data":data})
        e.update(tipo_update="callback_query",message_id=str(mid))
        return e
    def propuesta(self,entregar=True):
        raw={"estado":"PROPUESTA","items":[{"tipo":"GASTO","monto_texto":"1200","origen":"demo_billetera_a","destino":"","obligacion":"","descripcion":"cafe"}]}
        e=self.e("/ia Hoy gaste 1200 en cafe con demo_billetera_a")
        with patch("ia10.inferir",return_value=raw):r=self.enviar(e,marcar=entregar)
        return r["entrada_ref"].split(":")[-1][:24],8000+int(e["message_id"])
    def test_boton_confirmacion_y_repeticiones(self):
        b=self.foto();code,mid=self.propuesta()
        self.assertEqual(self.foto(),b)
        e=self.boton("v11:c:"+code,mid)
        r=self.enviar(e)
        self.assertEqual(r["movimientos"],1)
        b=self.foto();self.assertEqual(self.enviar(e),r)
        self.assertEqual(self.enviar(self.boton("v11:c:"+code,mid))["codigo"],"IA_PROPUESTA_YA_DECIDIDA")
        self.assertEqual(self.foto(),b)
        with closing(conectar(self.r,lectura=True)) as c:verificar(c)
    def test_boton_cancelar_y_binding(self):
        code,mid=self.propuesta();b=self.foto()
        self.assertEqual(self.enviar(self.boton("v11:x:"+code,mid+1))["codigo"],"IA_BOTON_NO_COINCIDE")
        self.assertEqual(self.enviar(self.boton("v11:x:"+code,mid))["resultado"],"IA_CANCELADA")
        self.assertEqual(self.enviar(self.boton("v11:c:"+code,mid))["codigo"],"IA_PROPUESTA_YA_DECIDIDA")
        self.assertEqual(self.foto(),b)
    def test_boton_sin_entrega_y_falso(self):
        code,mid=self.propuesta(False);b=self.foto()
        self.assertEqual(self.enviar(self.boton("v11:c:"+code,mid))["codigo"],"IA_PROPUESTA_NO_ENTREGADA")
        e=self.boton("v11:c:"+code,mid)
        with self.assertRaises(ErrorCity):self.enviar(dict(e,sender_id="999"))
        with self.assertRaises(ErrorCity):self.enviar(self.boton("v11:c:comando",mid))
        with self.assertRaises(ErrorCity):self.enviar(self.boton("GASTO | 1 | demo_billetera_a | x",mid))
        self.assertEqual(self.foto(),b)
    def test_menu_consulta_y_repeticion(self):
        b=self.foto();e=self.e("/menu");r=self.enviar(e)
        self.assertEqual(r["resultado"],"CONSULTA")
        mid=8000+int(e["message_id"])
        # evitar ID de recibo repetido en simulación: enviar manualmente cada acción
        for k in "srgimo":
            x=self.boton("v11:q:"+k,mid)
            r=captura08.procesar(self.r,x,reloj=T+timedelta(minutes=10))
            self.assertEqual(r["resultado"],"CONSULTA")
            self.assertEqual(captura08.procesar(self.r,x,reloj=T+timedelta(minutes=10))["entrega"],"EN_CURSO")
        x=self.boton("v11:q:s",mid+500)
        self.assertEqual(captura08.procesar(self.r,x,reloj=T+timedelta(minutes=10))["resultado"],"CONSULTA_INVALIDA")
        self.assertEqual(self.foto(),b)
    def test_referencias_cortas_y_reintento(self):
        import avanzadas09 as av
        from consultas07 import ejecutar
        self.enviar(self.e("/avanzado\nCOMPRA_CREDITO | 10000 | demo_tarjeta_a | Compra"))
        self.enviar(self.e("GASTO | 1200 | demo_efectivo | Cafe"))
        with closing(conectar(self.r,lectura=True)) as c:
            cc=c.execute("SELECT id FROM movimientos WHERE tipo='COMPRA_CREDITO'").fetchone()[0]
            g=c.execute("SELECT id FROM movimientos WHERE tipo='GASTO'").fetchone()[0]
        q=ejecutar(self.r,{"comando":"MOVIMIENTOS 5"})
        self.assertIn(g[:12],q["mensaje"]);self.assertNotIn(g,q["mensaje"])
        e=self.e("/avanzado\nDEVOLUCION | 2000 | demo_tarjeta_a | "+cc[:12]+" | Devolucion")
        self.assertEqual(self.enviar(e)["movimientos"],1)
        b=self.foto()
        with patch("avanzadas09.plan",side_effect=AssertionError("No reinterpretar")):
            self.assertEqual(self.enviar(e)["movimientos"],1)
        self.assertEqual(self.foto(),b)
        self.assertEqual(self.enviar(self.e("/avanzado\nCORREGIR | "+g[:12]+" | CONFIRMO | Ajuste\nGASTO | 900 | demo_billetera_a | Cafe"))["movimientos"],2)
        # Colisión sintética sobre una tabla aislada para probar el resolutor, sin tocar libro.
        import sqlite3
        with closing(sqlite3.connect(":memory:")) as c:
            c.execute("CREATE TABLE movimientos(id TEXT)")
            c.executemany("INSERT INTO movimientos VALUES (?)",[("a"*12+"1"*52,),("a"*12+"2"*52,)])
            from avanzadas09 import ErrorContenido
            with self.assertRaises(ErrorContenido) as err:av.resolver_ref(c,"a"*12,1)
            self.assertEqual(err.exception.codigo,"REFERENCIA_AMBIGUA")
            self.assertEqual(av.resolver_ref(c,"a"*12+"1"*52,1),"a"*12+"1"*52)
    def test_boton_expirado(self):
        code,mid=self.propuesta();b=self.foto()
        e=self.boton("v11:c:"+code,mid)
        ts=outbox.utc(T+timedelta(hours=25))
        e.update(fecha_mensaje_utc=ts,fecha_recepcion_utc=ts)
        r=captura08.procesar(self.r,e,reloj=T+timedelta(hours=25))
        self.assertEqual(r["codigo"],"IA_CONFIRMACION_FUERA_PLAZO")
        self.assertEqual(self.foto(),b)
    def test_recuperar_commit_antes_de_guardar_plan_corto(self):
        self.enviar(self.e("GASTO | 1200 | demo_efectivo | Cafe"))
        with closing(conectar(self.r,lectura=True)) as c:
            g=c.execute("SELECT id FROM movimientos WHERE tipo='GASTO'").fetchone()[0]
        e=self.e("/avanzado\nCORREGIR | "+g[:12]+" | CONFIRMO | Ajuste")
        with patch("avanzadas09.verificar",side_effect=RuntimeError("corte tras commit")):
            with self.assertRaises(RuntimeError):self.enviar(e)
        with closing(conectar(self.r,lectura=True)) as c:
            n=c.execute("SELECT count(*) FROM movimientos").fetchone()[0]
        with patch("avanzadas09.plan",side_effect=AssertionError("No resolver otra vez")):
            self.assertEqual(self.enviar(e)["movimientos"],1)
        with closing(conectar(self.r,lectura=True)) as c:
            self.assertEqual(c.execute("SELECT count(*) FROM movimientos").fetchone()[0],n)
            verificar(c)
    def test_alias_ambiguo(self):
        raw={"estado":"PROPUESTA","items":[{"tipo":"GASTO","monto_texto":"1200","origen":"banco","destino":"","obligacion":"","descripcion":"cafe"}]}
        with self.assertRaises(ValueError):ia10.estructurar("gaste 1200 en cafe con banco",raw,"2025-05-05")
        raw["items"][0]["origen"]="demo banco b"
        with self.assertRaises(ValueError):ia10.estructurar("gaste 1200 en cafe con demo banco b crédito",raw,"2025-05-05")
    def test_identidad_y_edicion(self):
        e=self.e("GASTO | 100 | demo_banco_b | Cafe");b=self.foto()
        for k,v in (("sender_id","456"),("bot_id","900000001"),("tipo_update","edited_message")):
            with self.assertRaises(ErrorCity):self.enviar(dict(e,**{k:v}))
        self.assertEqual(self.foto(),b)
    def test_consultas_lectura(self):
        b=self.foto()
        for cmd in ("SALDOS","SALDO demo_billetera_a","RESUMEN MES","INGRESOS MES","GASTOS MES","MOVIMIENTOS 5","OBLIGACIONES","HISTORICO 2025-04-01 2025-04-30"):
            self.assertEqual(self.enviar(self.e("/consulta "+cmd))["resultado"],"CONSULTA")
        self.assertEqual(b,self.foto())
    def test_api_gate_y_credencial(self):
        b=self.foto();tok="a"*64
        with api.servidor(self.r,tok,("127.0.0.1",0)) as server:
            th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
            try:
                url="http://127.0.0.1:"+str(server.server_address[1])
                def req(path,d=None,t=tok):
                    q=Request(url+path,data=None if d is None else json.dumps(d).encode(),headers={"X-City-Token":t,"Content-Type":"application/json"})
                    try:
                        with urlopen(q,timeout=10) as r:return r.status,json.load(r)
                    except HTTPError as e:return e.code,json.load(e)
                self.assertEqual(req("/health",t="x")[0],401)
                self.assertTrue(req("/health")[1]["solo_lectura"])
                e=self.e("GASTO | 100 | demo_banco_b | Cafe")
                self.assertEqual(req("/v1/captura/procesar",e)[0],423)
                self.assertEqual(req("/v1/registrar",e)[0],404)
                self.assertEqual(req("/v1/consultas/ejecutar",{"comando":"SALDOS"})[0],200)
                self.assertEqual(b,self.foto())
                autorizacion_path(self.r).write_text(canon({"autorizacion":marca(self.r)}))
                self.assertEqual(req("/v1/captura/procesar",e)[0],423)
                os.environ["CITY_WRITE_MOUNT"]="1"
                self.assertFalse(req("/health")[1]["solo_lectura"])
                self.assertEqual(req("/v1/captura/procesar",e)[1]["resultado"],"CONTABILIZADO")
                autorizacion_path(self.r).unlink()
                self.assertEqual(req("/v1/captura/procesar",e)[0],423)
            finally:server.shutdown();th.join()
    def test_activacion_local_explicita(self):
        from operar_demo import activar, previa
        from entorno_prod import escritura_autorizada
        shutil.copyfile(self.base,self.r)
        copia=Path(self.tmp.name)/"demo_respaldo.sqlite3"
        shutil.copyfile(self.r,copia)
        self.assertTrue(previa(self.r,copia)["escritura_bloqueada"])
        b=self.foto()
        os.environ["CITY_WRITE_MOUNT"]="1"
        with patch("builtins.input",return_value="NO"):
            with self.assertRaises(SystemExit):activar(self.r,copia)
        self.assertEqual(self.foto(),b)
        self.assertFalse(escritura_autorizada(self.r))
        with patch("builtins.input",return_value="AUTORIZO DEMO"),patch("builtins.print"):
            activar(self.r,copia)
        self.assertTrue(escritura_autorizada(self.r))
        with closing(conectar(self.r,lectura=True)) as c,closing(conectar(copia,lectura=True)) as d:
            for t in ("registros_origen","historial_analitico","movimientos","efectos","solicitudes_escritura","cuentas"):
                self.assertEqual(sorted(map(tuple,c.execute("SELECT * FROM "+t)),key=repr),sorted(map(tuple,d.execute("SELECT * FROM "+t)),key=repr))
            verificar(c)
    def test_guardia_rechaza_base_no_real(self):
        p=Path(self.tmp.name)/"vacia.sqlite3"
        with closing(conectar(p)) as c:
            migrar(c)
            with self.assertRaises(ErrorCity):verificar_base(c)
if __name__=="__main__":unittest.main()
