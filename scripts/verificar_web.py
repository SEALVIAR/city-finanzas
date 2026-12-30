"""Regresión completa de City Web sobre HTTP local, sólo con datos sintéticos."""
import ast
import importlib.metadata as md
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT=Path(__file__).resolve().parents[1]

def verificar_dependencias():
    if sys.prefix==sys.base_prefix:
        raise SystemExit("ENTORNO_VIRTUAL_REQUERIDO: instala web/requirements.lock.txt en .venv")
    lineas=(ROOT/"web/requirements.lock.txt").read_text(encoding="utf-8").splitlines()
    pines={}
    for l in lineas:
        if not l.strip():continue
        m=re.fullmatch(r"([A-Za-z0-9_.-]+)==([A-Za-z0-9_.+-]+)",l)
        if not m:raise SystemExit("LOCK_INVALIDO")
        pines[m[1]]=m[2]
    for nombre,version in pines.items():
        try: actual=md.version(nombre)
        except md.PackageNotFoundError:actual="NO_INSTALADO"
        if version!=actual:
            raise SystemExit(f"DEPENDENCIA_NO_COINCIDE: {nombre} {actual}; esperado {version}")
    subprocess.run([sys.executable,"-m","pip","check"],check=True)
    print(f"DEPENDENCIAS_WEB_OK: {len(pines)}/{len(pines)}",flush=True)

def verificar_frontera():
    mod=ast.parse((ROOT/"web/web08.py").read_text(encoding="utf-8"))
    importados=set()
    for n in ast.walk(mod):
        if isinstance(n,ast.Import):importados.update(a.name for a in n.names)
        if isinstance(n,ast.ImportFrom):importados.add(n.module)
    if importados!={"os","datetime","streamlit","plotly.graph_objects","cliente08","contrato08"}:
        raise SystemExit("IMPORTACIONES_UI_NO_PERMITIDAS")
    cfg=tomllib.loads((ROOT/"web/.streamlit/config.toml").read_text(encoding="utf-8"))
    if not (cfg["server"]["address"]=="127.0.0.1" and cfg["server"]["enableCORS"] is True
            and cfg["server"]["enableXsrfProtection"] is True and cfg["browser"]["gatherUsageStats"] is False):
        raise SystemExit("CONFIGURACION_UI_NO_PERMITIDA")
    print("FRONTERA_UI_OK: solo cliente HTTP; loopback; telemetria deshabilitada",flush=True)

def main():
    if len(sys.argv)!=1 or not __debug__:
        raise SystemExit("Uso: python -B scripts/verificar_web.py (sin -O ni argumentos)")
    for k in list(os.environ):
        if k.startswith(("CITY_","CITY08_","STREAMLIT_")) or k.lower().endswith("_proxy"):
            os.environ.pop(k,None)
    os.environ["CITY_PROFILE"]=str(ROOT/"config/demo.example.json")
    os.environ["PYTHONDONTWRITEBYTECODE"]="1"
    verificar_dependencias()
    verificar_frontera()
    with tempfile.TemporaryDirectory(prefix="city08r-home-") as home:
        # No cargar preferencias ni secretos Streamlit de la cuenta del usuario.
        os.environ.update(HOME=home,USERPROFILE=home,XDG_CONFIG_HOME=home,
                          STREAMLIT_BROWSER_GATHER_USAGE_STATS="false",
                          STREAMLIT_SERVER_ADDRESS="127.0.0.1")
        subprocess.run([sys.executable,"-B",str(ROOT/"scripts/verificar_backend.py")],check=True)
        for p in ("backend","web","tests/fixtures","tests/ui"):
            sys.path.insert(0,str(ROOT/p))
        os.chdir(ROOT/"web")
        suite=unittest.TestLoader().discover(str(ROOT/"tests/ui"),pattern="test_web*.py")
        if suite.countTestCases()!=18:raise SystemExit("BATERIA_UI_INCOMPLETA")
        r=unittest.TextTestRunner(verbosity=2).run(suite)
        if not r.wasSuccessful() or r.testsRun!=18 or r.skipped:
            raise SystemExit("CITY_UI_FALLO")
    print("CITY_WEB_08R_2_3_VERIFICADO")

if __name__=="__main__":main()
