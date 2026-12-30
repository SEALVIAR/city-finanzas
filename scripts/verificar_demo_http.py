"""Comprobación en vivo del arranque demo; no depende de cuentas ni rutas externas."""
import argparse
import asyncio
from contextlib import closing
from hashlib import sha256
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = Path("/tmp/city08r-demo")
for d in ("backend", "tests/fixtures", "web"):
    sys.path.insert(0, str(ROOT / d))
from contrato08 import INTEGRACION, HEADER_WEB, RUTA_WEB_SALUD
from cliente08 import Cliente08


def exigir(ok, codigo):
    if not ok:
        raise RuntimeError(codigo)


def raw(port, metodo, ruta, headers=None, cuerpo=None):
    with closing(HTTPConnection("127.0.0.1", port, timeout=5)) as conn:
        conn.request(metodo, ruta, body=cuerpo, headers=headers or {})
        respuesta = conn.getresponse()
        return respuesta.status, respuesta.read(16384)


async def comprobar_web_servida(puerto):
    # Streamlit 1.66.1 está fijado en el lock. Se verifica el proceso servidor
    # real por su canal WebSocket local, además de AppTest (que corre aparte).
    from tornado.httpclient import HTTPRequest
    from tornado.websocket import websocket_connect
    from streamlit.proto.BackMsg_pb2 import BackMsg
    from streamlit.proto.ForwardMsg_pb2 import ForwardMsg
    from streamlit.proto.Alert_pb2 import Alert

    conn = await websocket_connect(
        HTTPRequest(f"ws://127.0.0.1:{puerto}/_stcore/stream",
                    headers={"Origin": f"http://127.0.0.1:{puerto}"}),
        subprotocols=["streamlit"])
    try:
        solicitud = BackMsg()
        solicitud.rerun_script.SetInParent()
        await conn.write_message(solicitud.SerializeToString(), binary=True)
        metricas = []
        graficos = 0
        while True:
            datos = await conn.read_message()
            exigir(isinstance(datos, bytes), "WEBSOCKET_CERRADO")
            msg = ForwardMsg.FromString(datos)
            if msg.HasField("delta") and msg.delta.HasField("new_element"):
                elem = msg.delta.new_element
                tipo = elem.WhichOneof("type")
                exigir(tipo != "exception", "WEB_SERVIDA_EXCEPCION")
                exigir(tipo != "alert" or elem.alert.format != Alert.ERROR, "WEB_SERVIDA_ERROR")
                if tipo == "metric":
                    metricas.append(elem.metric.body)
                elif tipo == "plotly_chart":
                    graficos += 1
            if msg.HasField("script_finished"):
                exigir(msg.script_finished == ForwardMsg.FINISHED_SUCCESSFULLY,
                       "WEB_SERVIDA_NO_FINALIZADA")
                break
        exigir(len(metricas) == 4 and "$30.980,81" in metricas and graficos == 2,
               "WEB_SERVIDA_ORACULO_NO_COINCIDE")
    finally:
        conn.close()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--health", action="store_true", help="Salud rápida para Docker")
    args = parser.parse_args()
    cfg = json.loads((RUNTIME / "control.json").read_text(encoding="utf-8"))
    cl = Cliente08(cfg["api"], cfg["lector"], entorno=INTEGRACION)
    exigir(cl.salud()["solo_lectura"] is True, "API_NO_LECTURA")
    exigir(raw(cfg["web"], "GET", "/_stcore/health")[0] == 200, "STREAMLIT_NO_LISTO")
    if args.health:
        return
    # El oráculo es independiente del resultado HTTP (mismo contrato de 08R.2.3).
    d = cl.consultar("DASHBOARD", desde="2025-05-01", hasta="2025-05-05",
                      fecha_saldo="2025-05-05")["resultado"]
    esperado_saldos = {"activos_centavos": 3113081, "pasivos_centavos": 15000,
                       "patrimonio_centavos": 3098081}
    esperado_resumen = {"ingresos_centavos": 123456, "gastos_centavos": 25375,
                        "resultado_neto_centavos": 98081}
    exigir(all(d["saldos"][k] == v for k, v in esperado_saldos.items()), "SALDOS_NO_COINCIDEN")
    exigir(all(d["resumen"][k] == v for k, v in esperado_resumen.items()), "RESUMEN_NO_COINCIDE")
    exigir(len(d["saldos"]["cuentas"]) == 9, "CATALOGO_NO_COINCIDE")
    exigir(cl.consultar("MOVIMIENTOS", desde="2025-05-01", hasta="2025-05-05",
                         limite=100)["resultado"]["total"] == 35, "MOVIMIENTOS_NO_COINCIDEN")
    from verificar_consultas_demo import verificar_consultas
    verificar_consultas(cl)
    print("API_WEB_Y_ORACULO_DEMO_OK: 12 consultas; 35 movimientos; 9 cuentas")
    w = {"X-City-Token": cfg["escritor"], "Content-Type": "application/json"}
    status, body = raw(cfg["api"], "GET", "/health", w)
    exigir(status == 200 and json.loads(body)["modo_escritura"] == "BLOQUEADA", "ESCRITURA_NO_BLOQUEADA")
    for ruta in ("/v1/captura/procesar", "/v1/captura/marcar"):
        exigir(raw(cfg["api"], "POST", ruta, w, b"{}")[0] == 423, "ESCRITURA_NO_RECHAZADA")
        exigir(raw(cfg["api"], "POST", ruta, {HEADER_WEB: cfg["lector"]}, b"{}")[0] == 404,
               "LECTOR_ACCEDE_A_ESCRITURA")
    exigir(raw(cfg["api"], "GET", RUTA_WEB_SALUD)[0] == 401, "TOKEN_NO_EXIGIDO")
    exigir(raw(cfg["api"], "GET", RUTA_WEB_SALUD, {HEADER_WEB: cfg["escritor"]})[0] == 401,
           "ROLES_NO_SEPARADOS")
    # AppTest ejecuta la interfaz original contra la API viva, no una API simulada.
    for k in list(os.environ):
        if k.startswith(("CITY_", "CITY08_", "STREAMLIT_")) or k.lower().endswith("_proxy"):
            os.environ.pop(k, None)
    os.environ.update(HOME=str(RUNTIME / "home"), USERPROFILE=str(RUNTIME / "home"),
                      XDG_CONFIG_HOME=str(RUNTIME / "home"),
                      CITY08_MODO="LOCAL_INTEGRACION", CITY08_PUERTO_API=str(cfg["api"]),
                      CITY08_TOKEN_INTEGRACION=cfg["lector"],
                      STREAMLIT_BROWSER_GATHER_USAGE_STATS="false")
    os.chdir(ROOT / "web")
    asyncio.run(asyncio.wait_for(comprobar_web_servida(cfg["web"]), timeout=40))
    print("STREAMLIT_WEBSOCKET_REAL_OK")
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_file(str(ROOT / "web/web08.py"), default_timeout=30).run()
    exigir(len(app.exception) == len(app.error) == 0, "UI_DEMO_ERROR")
    exigir(len(app.metric) == 4 and "$30.980,81" in [m.value for m in app.metric],
           "UI_DEMO_ORACULO_NO_COINCIDE")
    exigir(len(app.get("plotly_chart")) == 2, "UI_DEMO_GRAFICOS_NO_COINCIDEN")
    print("UI_DEMO_APPTEST_OK")
    p = RUNTIME / "fixture.sqlite3"
    exigir(sha256(p.read_bytes()).hexdigest() == cfg["sha256"], "BASE_MODIFICADA")
    exigir(not list(RUNTIME.glob("fixture.sqlite3-*")), "ARCHIVO_LATERAL_INESPERADO")
    exigir(not any((RUNTIME / "estado").iterdir()), "ESTADO_MODIFICADO")
    print("PERMISOS_Y_HUELLA_DEMO_OK")
    print("CITY_DEMO_HTTP_VERIFICADO")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("OPTIMIZACION_NO_ADMITIDA")
    main()
