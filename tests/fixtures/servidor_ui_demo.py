"""Servidor HTTP real en loopback sobre una fixture nueva; sin acceso a producción."""
import hashlib
import os
import secrets
import tempfile
from pathlib import Path
from threading import Thread
from unittest.mock import patch
from contextlib import contextmanager, ExitStack
from fixture_integracion08 import poblar
from contrato08 import INTEGRACION
import api

@contextmanager
def servidor_ui_demo():
    with ExitStack() as stack:
        root=Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="city08r-ui-")))
        libro=poblar(root/"fixture.sqlite3")
        estado=root/"estado";estado.mkdir()
        writer=secrets.token_hex(32);reader=secrets.token_hex(32)
        servidor=stack.enter_context(api.servidor(libro,writer,("127.0.0.1",0),web_token=reader,web_entorno=INTEGRACION))
        hilo=Thread(target=servidor.serve_forever,daemon=True);hilo.start()
        def cerrar():
            servidor.shutdown();hilo.join(timeout=5)
        stack.callback(cerrar)
        cfg={"CITY_STATE":str(estado),"CITY_WRITE_MOUNT":"0",
             "CITY08_MODO":"LOCAL_INTEGRACION","CITY08_TOKEN_INTEGRACION":reader,
             "CITY08_PUERTO_API":str(servidor.server_port)}
        stack.enter_context(patch.dict(os.environ,cfg))
        yield libro,estado,reader,writer,servidor.server_port

def fotografia(root):
    # Todos los archivos, no sólo el libro: detecta un lateral, WAL, journal o archivo inesperado.
    return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}
