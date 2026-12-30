"""Ejecuta regresiones Python/Web y 60 pruebas JS sin servicios reales.

Node puede ejecutarse localmente o en un contenedor aislado sin red. Sólo se
transmiten vectores sintéticos por stdin, nunca la base ni el token del escritor.
"""
import argparse
from contextlib import closing
from datetime import datetime,timezone
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
from threading import Thread
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
IMAGEN_NODE="node:24.24.0-bookworm-slim"

ARCHIVOS_JS=(
    "automation/n8n/city.workflow.template.json",
    "automation/apps_script/Code.gs",
    "automation/apps_script/properties.example.json",
    "tests/automation/test_workflow.js",
    "tests/automation/test_capture.js",
    "tests/automation/test_contrato.js",
    "scripts/verificar_automatizaciones.js",
)

def ejecutar_node(modo,vectores):
    # Copiar sólo siete archivos de texto conocidos a un directorio temporal vacío.
    # Ni .venv ni la base/estado del ensayo se montan en un contenedor.
    with tempfile.TemporaryDirectory(prefix="city08r-node-") as tmp:
        raiz=Path(tmp)
        for f in ARCHIVOS_JS:
            origen=ROOT/f;destino=raiz/f
            if not origen.is_file() or origen.is_symlink():raise SystemExit("ARCHIVO_JS_INVALIDO")
            destino.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(origen,destino)
        if modo=="local":
            exe=shutil.which("node")
            if not exe:raise SystemExit("NODE_NO_DISPONIBLE: use --docker o Node 24.24.0")
            cmd=[exe,str(raiz/"scripts/verificar_automatizaciones.js")]
        else:
            exe=shutil.which("docker")
            if not exe:raise SystemExit("DOCKER_NO_DISPONIBLE")
            cmd=[exe,"run","--rm","-i","--pull=never","--network","none","--read-only",
                 "--cap-drop","ALL","--security-opt","no-new-privileges",
                 "--mount",f"type=bind,source={raiz},target=/repo,readonly",
                 "--workdir","/repo",IMAGEN_NODE,"node","scripts/verificar_automatizaciones.js"]
        subprocess.run(cmd,input=json.dumps(vectores,ensure_ascii=False).encode("utf-8"),check=True,cwd=raiz)

def vectores_demo():
    for sub in ("backend","tests/fixtures","web"):
        sys.path.insert(0,str(ROOT/sub))
    import api
    from fixture_integracion08 import poblar,configurar_escritor,ORACULO
    from fixture_agente import BOT,CHAT
    from city04.db import conectar,verificar
    # Fixture y lateral nuevos, autorizados solamente para estas pruebas.
    with tempfile.TemporaryDirectory(prefix="city08r-auto-") as tmp:
        root=Path(tmp);p=poblar(root/"demo.sqlite3");estado=root/"estado"
        configurar_escritor(p,estado)
        token=secrets.token_hex(32)
        with patch.dict(os.environ,{"CITY_STATE":str(estado),"CITY_WRITE_MOUNT":"1"}):
            with api.servidor(p,token,("127.0.0.1",0)) as server:
                t=Thread(target=server.serve_forever,daemon=True);t.start()
                def post(ruta,data):
                    with closing(HTTPConnection("127.0.0.1",server.server_port,timeout=15)) as c:
                        c.request("POST",ruta,json.dumps(data,ensure_ascii=False).encode("utf-8"),{"X-City-Token":token,"Content-Type":"application/json"})
                        res=c.getresponse();body=json.loads(res.read())
                        if res.status!=200:raise RuntimeError(f"API_DEMO_NO_OK: {res.status}")
                        return body
                def cuenta():
                    with closing(conectar(p,lectura=True)) as c:
                        return c.execute("SELECT count(*) FROM movimientos WHERE tipo<>'APERTURA'").fetchone()[0]
                try:
                    antes=cuenta()
                    assert antes==ORACULO["n_movimientos"]
                    ts="2025-05-02T15:00:00.000Z";recepcion="2025-05-02T15:01:00.000Z"
                    fecha=int(datetime.fromisoformat(ts.replace("Z","+00:00")).timestamp())
                    propuesta={"estado":"PROPUESTA","items":[{"tipo":"GASTO","monto_texto":"1200","origen":"demo_billetera_a","destino":"","obligacion":"","descripcion":"cafe"}]}
                    escenarios=[
                        ("registro","GASTO | 100 | demo_efectivo | Prueba ficticia","CONTABILIZADO",1),
                        ("menu","/menu","CONSULTA",0),
                        ("propuesta IA simulada","/ia Hoy gaste 1200 en cafe con demo_billetera_a","IA_PROPUESTA",0),
                    ]
                    datos=[]
                    with patch("ia10.inferir",return_value=propuesta):
                        for i,(nombre,txt,esperado,n) in enumerate(escenarios,1):
                            update_id=1000+i
                            upd={"update_id":update_id,"message":{"message_id":update_id,"chat":{"id":int(CHAT),"type":"private"},
                               "from":{"id":int(CHAT),"is_bot":False},"date":fecha,"text":txt}}
                            e={"bot_id":BOT,"update_id":str(update_id),"message_id":str(update_id),"chat_id":CHAT,"sender_id":CHAT,
                               "tipo_update":"message","texto_original_json":json.dumps(txt,ensure_ascii=False),"fecha_mensaje_utc":ts,"fecha_recepcion_utc":recepcion}
                            reloj=int(datetime.now(timezone.utc).timestamp()*1000)
                            n0=cuenta()
                            r=post("/v1/captura/procesar",e)
                            assert (r["entorno"],r["resultado"],r["movimientos"],r["entrega"])==("ENSAYO_INTEGRACION",esperado,n,"RECLAMADA")
                            assert cuenta()==n0+n
                            m={k:r[k] for k in ("entrada_ref","resultado_ref","lease_id")}|{"tipo":"ENVIADA","telegram_message_id":str(2000+i)}
                            terminal=post("/v1/captura/marcar",m)
                            assert terminal["entrega"]=="ENVIADA"
                            repetido=post("/v1/captura/procesar",e)
                            assert repetido==terminal and cuenta()==n0+n
                            datos.append({"nombre":nombre,"update":upd,"recepcion":recepcion,"solicitud":e,
                                          "reloj_ms":reloj,"resultado":r,"marca":m,"terminal":terminal,"repetido":repetido})
                    assert cuenta()==antes+1
                    with closing(conectar(p,lectura=True)) as c:verificar(c)
                    return datos
                finally:
                    server.shutdown();t.join()

def main():
    if not __debug__:raise SystemExit("NO_USAR_OPTIMIZACION")
    parser=argparse.ArgumentParser(description=__doc__)
    grupo=parser.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--node-local",action="store_true",help="Node 24.24.0 instalado")
    grupo.add_argument("--docker",action="store_true",help="imagen Node ya descargada; contenedor sin red")
    args=parser.parse_args()
    for k in list(os.environ):
        if k.startswith(("CITY_","CITY08_","STREAMLIT_","NODE_")) or k.lower().endswith("_proxy"):
            os.environ.pop(k,None)
    os.environ["CITY_PROFILE"]=str(ROOT/"config/demo.example.json")
    if not shutil.which("docker" if args.docker else "node"):
        raise SystemExit("RUNTIME_JS_NO_DISPONIBLE")
    subprocess.run([sys.executable,"-B",str(ROOT/"scripts/verificar_web.py")],check=True)
    v=vectores_demo()
    print("BACKEND_AUTOMATIZACION_HTTP_OK: 3/3 (sin duplicar y sin cuentas reales)",flush=True)
    ejecutar_node("docker" if args.docker else "local",v)
    print("CITY_AUTOMATIZACION_08R_2_4_VERIFICADO")

if __name__=="__main__":main()
