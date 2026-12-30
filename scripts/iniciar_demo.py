"""Arranque reproducible: exclusivamente fixture temporal, API en loopback y Web."""
import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import subprocess
import sys
from threading import Thread

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = Path("/tmp/city08r-demo")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contenedor", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("OPTIMIZACION_NO_ADMITIDA")
    if args.contenedor and not Path("/.dockerenv").is_file():
        raise SystemExit("ARRANQUE_CONTENEDOR_REQUERIDO")
    # Rechazar directorios existentes, nunca abrir una base aportada por el usuario.
    RUNTIME.mkdir(mode=0o700, exist_ok=False)
    try:
        for k in list(os.environ):
            if k.startswith(("CITY_", "CITY08_", "STREAMLIT_")) or k.lower().endswith("_proxy"):
                os.environ.pop(k, None)
        home = RUNTIME / "home"
        estado = RUNTIME / "estado"
        home.mkdir(mode=0o700)
        estado.mkdir(mode=0o700)
        os.environ.update(CITY_PROFILE=str(ROOT / "config/demo.example.json"),
                          CITY_STATE=str(estado), CITY_WRITE_MOUNT="0",
                          HOME=str(home), USERPROFILE=str(home), XDG_CONFIG_HOME=str(home),
                          PYTHONDONTWRITEBYTECODE="1")
        for d in ("backend", "tests/fixtures", "web"):
            sys.path.insert(0, str(ROOT / d))
        from fixture_integracion08 import poblar
        from contrato08 import INTEGRACION
        import api

        libro = poblar(RUNTIME / "fixture.sqlite3")
        libro.chmod(0o400)
        escritor, lector = secrets.token_hex(32), secrets.token_hex(32)
        puerto_web = 8501 if args.contenedor else 18501
        with ExitStack() as stack:
            srv = stack.enter_context(api.servidor(libro, escritor, ("127.0.0.1", 0),
                                                     web_token=lector, web_entorno=INTEGRACION))
            hilo = Thread(target=srv.serve_forever, daemon=True)
            hilo.start()

            def cerrar_api():
                srv.shutdown()
                hilo.join(timeout=5)
            stack.callback(cerrar_api)

            # Sólo para el verificador interno: nunca se imprime ni se versiona.
            fd = os.open(RUNTIME / "control.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"api": srv.server_port, "web": puerto_web,
                           "lector": lector, "escritor": escritor,
                           "sha256": sha256(libro.read_bytes()).hexdigest()}, f)
            env = os.environ.copy()
            env["PYTHONPATH"] = str(ROOT / "backend")
            env.pop("CITY_STATE", None)
            env.pop("CITY_PROFILE", None)
            env.pop("CITY_WRITE_MOUNT", None)
            env.update(CITY08_MODO="LOCAL_INTEGRACION", CITY08_PUERTO_API=str(srv.server_port),
                       CITY08_TOKEN_INTEGRACION=lector)
            # Comprobar importaciones en el mismo entorno del proceso Web, no en el lanzador.
            subprocess.run([sys.executable, "-B", "-c",
                            "from cliente08 import Cliente08; from contrato08 import INTEGRACION"],
                           cwd=ROOT / "web", env=env, check=True)
            web = subprocess.Popen(
                [sys.executable, "-B", "-m", "streamlit", "run", "web08.py",
                 "--server.address=" + ("0.0.0.0" if args.contenedor else "127.0.0.1"),
                 "--server.port=" + str(puerto_web), "--server.headless=true",
                 "--browser.gatherUsageStats=false"],
                cwd=ROOT / "web", env=env)

            def cerrar_web():
                if web.poll() is None:
                    web.terminate()
                    try:
                        web.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        web.kill()
                        web.wait()
            stack.callback(cerrar_web)

            def detener(*_):
                raise KeyboardInterrupt
            signal.signal(signal.SIGTERM, detener)
            signal.signal(signal.SIGINT, detener)
            print("CITY_DEMO_INICIANDO (solo datos ficticios, escritura bloqueada)", flush=True)
            try:
                rc = web.wait()
                if rc:
                    raise SystemExit(rc)
                raise SystemExit("WEB_FINALIZADA_INESPERADAMENTE")
            except KeyboardInterrupt:
                pass
    finally:
        shutil.rmtree(RUNTIME)


if __name__ == "__main__":
    main()
