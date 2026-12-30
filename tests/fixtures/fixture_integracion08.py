"""Fixtura ficticia de integración. No importa Excel ni abre rutas ajenas al ensayo."""
from pathlib import Path
from contextlib import closing
import os, secrets
from unittest.mock import patch

from fixture_agente import fixture, BOT, CHAT
from city04 import servicio
from city04.db import conectar, verificar, canon
from entorno_prod import marca, autorizacion_path, verificar_base
import captura08, ia10, registro, outbox, avisos_aclaracion

DESDE = "2025-05-01"
HASTA = "2025-05-05"
PERIODO = {"desde": DESDE, "hasta": HASTA}
ORACULO = {"ingresos_centavos": 123456, "gastos_centavos": 25375,
           "resultado_neto_centavos": 98081, "patrimonio_centavos": 3098081,
           "activos_centavos": 3113081, "pasivos_centavos": 15000,
           "n_movimientos": 35}
MARCA_DIR = "ensayo_integracion_city08"
TOKEN_ESCRITOR = "escritor_sintetico.txt"
TOKEN_WEB = "web_sintetico.txt"


def operar(c, ref, ops):
    return servicio.registrar(c, "fixture:integracion:" + ref,
        origen={"fuente":"MANUAL","referencia":"fixture:integracion:"+ref,"contenido":{"sintetico":True}},
        operaciones=[dict(o,item=str(i),fecha=DESDE) for i,o in enumerate(ops,1)])


def poblar(p):
    # Es una ruta de prueba nueva, jamás sobre un archivo existente.
    if p.exists() or p.is_symlink() or p.parent.is_symlink():
        raise ValueError("FIXTURE_EXISTENTE")
    fixture(p)
    with closing(conectar(p)) as c:
        servicio.configurar(c,"fixture:categorias",categorias=[
            {"id":"demo_i","nombre":"Ingreso ficticio","tipo":"INGRESO"},
            {"id":"demo_g","nombre":"Gasto ficticio","tipo":"GASTO"}])
        operar(c,"operaciones",[
            {"tipo":"INGRESO","importe_centavos":123456,"descripcion":"DEMO ingreso","destino":"demo_banco_a","categoria_id":"demo_i"},
            {"tipo":"GASTO","importe_centavos":2345,"descripcion":"DEMO gasto","origen":"demo_efectivo","categoria_id":"demo_g"},
            {"tipo":"TRANSFERENCIA","importe_centavos":11111,"descripcion":"DEMO transferencia","origen":"demo_banco_a","destino":"demo_billetera_a"},
            {"tipo":"COMPRA_CREDITO","importe_centavos":20000,"descripcion":"DEMO compra","origen":"demo_tarjeta_b","categoria_id":"demo_g"},
            {"tipo":"PAGO_TARJETA","importe_centavos":5000,"descripcion":"DEMO pago","origen":"demo_banco_a","destino":"demo_tarjeta_b"},
        ]+[{"tipo":"GASTO","importe_centavos":101,"descripcion":"DEMO microgasto","origen":"demo_billetera_a"} for _ in range(30)])
        verificar_base(c);verificar(c)
    return p


def configurar_escritor(p, estado):
    # Sólo se permite después de validar la marca específica de esta fixture.
    from lectura_web_prod import lectura_web
    from contrato08 import INTEGRACION
    with lectura_web(p,INTEGRACION):pass
    estado.mkdir(exist_ok=False)
    with patch.dict(os.environ,{"CITY_STATE":str(estado),"CITY_WRITE_MOUNT":"1"}):
        captura08.configurar(p,BOT,CHAT,"2025-05-01T05:00:00.000Z")
        ia10.configurar(p,"2025-05-01T05:00:00.000Z","a"*64)
        with closing(conectar(p)) as c:
            registro.inicializar_adaptador(c);outbox.inicializar(c);avisos_aclaracion.inicializar(c)
        autorizacion_path(p).write_text(canon({"autorizacion":marca(p)}),encoding="utf-8")


def generar_directorio(root):
    # Se fija por el ejecutable, no se acepta ruta de producción por argumentos.
    root.mkdir(mode=0o700,exist_ok=False)
    datos=root/"datos";datos.mkdir(mode=0o700)
    p=poblar(datos/"city.sqlite3")
    configurar_escritor(p,root/"estado")
    for nombre in (TOKEN_ESCRITOR,TOKEN_WEB):
        fd=os.open(root/nombre,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w",encoding="ascii") as f:f.write(secrets.token_hex(32)+"\n")
    (root/"MARCA_ENSAYO").write_text(MARCA_DIR,encoding="ascii")
    return p
