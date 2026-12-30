"""Regresión de TCP/HTTP: errores aunque el cliente envíe el cuerpo después de cabeceras."""
import hashlib
import http.client
import json
import os
import secrets
import select
import tempfile
import threading
from pathlib import Path
from contextlib import closing
from unittest import TestCase
from unittest.mock import patch
from fixture_agente import fixture
from contrato08 import HEADER_WEB, RUTA_CONSULTA
import api

class RechazosHTTP(TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.p=self.root/"demo.sqlite3";fixture(self.p)
        estado=self.root/"estado";estado.mkdir()
        p=patch.dict(os.environ,{"CITY_STATE":str(estado),"CITY_WRITE_MOUNT":"0"})
        p.start();self.addCleanup(p.stop)
        self.writer=secrets.token_hex(32);self.reader=secrets.token_hex(32)
        self.s=api.servidor(self.p,self.writer,("127.0.0.1",0),web_token=self.reader)
        th=threading.Thread(target=self.s.serve_forever,daemon=True);th.start()
        def cerrar():
            self.s.shutdown();th.join();self.s.server_close()
        self.addCleanup(cerrar)
        self.h=self.foto()
    def foto(self):
        return {p.relative_to(self.root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.root.rglob("*") if p.is_file()}

    def fragmentado(self,ruta,headers,body,esperado):
        with closing(http.client.HTTPConnection("127.0.0.1",self.s.server_port,timeout=5)) as c:
            c.putrequest("POST",ruta)
            c.putheader("Content-Length",str(len(body)))
            for k,v in headers.items():c.putheader(k,v)
            c.endheaders()
            # Si el servidor antiguo contestaba antes de recibir el cuerpo, esta aserción
            # falla incluso en sistemas donde cerrar TCP no produce WinError 10053.
            self.assertFalse(select.select([c.sock],[],[],0.15)[0],"RESPUESTA_ANTES_DEL_CUERPO")
            c.send(body)
            r=c.getresponse()
            self.assertEqual(r.status,esperado);self.assertEqual(r.getheader("Connection"),"close")
            self.assertIsInstance(json.loads(r.read()),dict)

    def test_rechazos_fragmentados_sin_escritura(self):
        w={"X-City-Token":self.writer,"Content-Type":"application/json"}
        ro={HEADER_WEB:self.reader,"Content-Type":"application/json"}
        casos=[
            ("/v1/registrar",w,b'{"demo":true}',404),
            ("/v1/captura/procesar",w,b'{"demo":true}',423),
            ("/v1/registrar",dict(w,**{"X-City-Token":"x"}),b'{"demo":true}',401),
            ("/v1/web/ruta-inexistente",ro,b'{"demo":true}',404),
            (RUTA_CONSULTA,dict(ro,**{HEADER_WEB:self.writer}),b'{"demo":true}',401),
            (RUTA_CONSULTA,dict(ro,**{"Content-Type":"text/plain"}),b'{"demo":true}',400),
            (RUTA_CONSULTA,ro,b'x'*8193,413),
        ]
        for ruta,headers,body,codigo in casos:
            with self.subTest(ruta=ruta,codigo=codigo):
                self.fragmentado(ruta,headers,body,codigo)
        self.assertEqual(self.foto(),self.h)

    def test_descartar_acotado_sin_espera_indefinida(self):
        # Cuerpo omitido: el servidor espera como máximo un segundo, no 15 ni indefinidamente.
        from time import monotonic
        for longitud in (10,api.MAX_DESCARTE+1):
            with self.subTest(longitud=longitud),closing(http.client.HTTPConnection("127.0.0.1",self.s.server_port,timeout=5)) as c:
                c.putrequest("POST","/v1/registrar")
                c.putheader("Content-Length",str(longitud))
                c.putheader("X-City-Token",self.writer)
                c.putheader("Content-Type","application/json")
                inicio=monotonic();c.endheaders()
                r=c.getresponse();self.assertEqual(r.status,404);r.read()
                self.assertLess(monotonic()-inicio,3.5)
        self.assertEqual(self.foto(),self.h)
