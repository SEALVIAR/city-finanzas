"""Verificación de 08R.2.1. No acepta rutas, no usa cuentas externas."""
from hashlib import sha256
from pathlib import Path
import sqlite3
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
HASHES = {'backend/city04/__init__.py': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855', 'backend/city04/archivos.py': '01c06556bcef91f2f7df20f10475e94b7d7644f96ca00603bcdc069ca7ebb79f', 'backend/city04/consultas.py': '1ac535ec6dd8fc7af92cecb5b4e8bb89ec1a40fc432abfbea912c41b9e7b3c39', 'backend/city04/db.py': '9647524fb9dcbd39044ae53ca96c1d09fea3733a23c6613c90eaaf8b0eae34e3', 'backend/city04/servicio.py': 'e41f8a0b8dace72f169178ccf029984c50e8333190ea0cfec025846ae508be96', 'backend/migrations/001_historial.sql': 'af2a26213f961d0e70dcfc3c864c255b88fd9ca130a38358d43e3322550e8322', 'backend/migrations/002_operativo.sql': '268494e8659e7e819a6ca8d6fe7fec4e4898eef8804f8249ca8a8d9c2dad3683', 'backend/migrations/003_inmutabilidad_historial.sql': '700fb737b4e09d98c2556f647ea01c9dd67d45be99e09778dc6bb875093bb184'}

def main():
    if len(sys.argv) != 1:
        raise SystemExit("Uso: python -B scripts/verificar_nucleo.py (sin argumentos)")
    if sqlite3.sqlite_version_info < (3, 37):
        raise SystemExit("Se requiere SQLite >= 3.37")
    for rel, expected in HASHES.items():
        p = ROOT / rel
        if not p.is_file() or sha256(p.read_bytes()).hexdigest() != expected:
            raise SystemExit(f"HUELLA_NUCLEO_NO_COINCIDE: {rel}")
    print(f"HUELLAS_NUCLEO_OK: {len(HASHES)}/{len(HASHES)}", flush=True)
    print(f"Python {sys.version.split()[0]} | SQLite {sqlite3.sqlite_version}", flush=True)
    sys.path.insert(0, str(ROOT / "backend"))
    sys.path.insert(0, str(ROOT / "tests" / "fixtures"))
    suite = unittest.TestLoader().discover(str(ROOT / "tests" / "backend"), pattern="test_fixture08.py")
    if suite.countTestCases() != 16:
        raise SystemExit("BATERIA_INCOMPLETA")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful() or result.testsRun != 16 or result.skipped:
        raise SystemExit("CITY_NUCLEO_FALLO")
    print("CITY_NUCLEO_08R_2_1_VERIFICADO")

if __name__ == "__main__":
    main()
