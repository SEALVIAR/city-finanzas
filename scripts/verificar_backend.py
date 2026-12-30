"""Ejecuta el núcleo y las pruebas del backend integrado sólo sobre fixtures."""
from pathlib import Path
import os, subprocess, sys, unittest
ROOT=Path(__file__).resolve().parents[1]

def main():
    if len(sys.argv)!=1 or not __debug__:
        raise SystemExit("Uso: python -B scripts/verificar_backend.py (sin -O ni argumentos)")
    # No heredar perfil, estado, autorización ni proxy del entorno del usuario.
    for k in list(os.environ):
        if k.startswith("CITY_") or k.startswith("CITY08_") or k.lower().endswith("_proxy"):
            os.environ.pop(k,None)
    os.environ["CITY_PROFILE"]=str(ROOT/"config"/"demo.example.json")
    os.environ["PYTHONDONTWRITEBYTECODE"]="1"
    subprocess.run([sys.executable,"-B",str(ROOT/"scripts"/"verificar_nucleo.py")],check=True)
    for p in ("backend","tests/fixtures","tests/backend","tests/integration","web"):
        sys.path.insert(0,str(ROOT/p))
    suite=unittest.TestSuite()
    for directorio,patron,n in (("backend","test_agente_demo.py",18),
                                ("backend","test_guardas_demo.py",12),
                                ("backend","test_http_rechazos.py",2),
                                ("integration","test_web_integrada.py",20)):
        s=unittest.TestLoader().discover(str(ROOT/"tests"/directorio),pattern=patron)
        if s.countTestCases()!=n:raise SystemExit("BATERIA_INCOMPLETA")
        suite.addTest(s)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful() or result.testsRun!=52 or result.skipped:
        raise SystemExit("CITY_BACKEND_FALLO")
    print("CITY_BACKEND_08R_2_2_VERIFICADO")

if __name__=="__main__":main()
