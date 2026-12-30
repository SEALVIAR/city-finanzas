"""Control offline de árbol permitido antes de Git. No accede a datos externos."""
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
from urllib.parse import urlsplit
import uuid

ROOT = Path(__file__).resolve().parents[1]
MANIFIESTO = "config/archivos_repo.txt"
# No incluir valores secretos en mensajes. El patrón no sustituye revisión humana.
PATRONES = {
    "TOKEN_TELEGRAM": r"(?<!\d)\d{6,12}:[A-Za-z0-9_-]{30,50}",
    "TOKEN_PROVEEDOR": r"(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AIza[0-9A-Za-z_-]{35}|sk-[A-Za-z0-9_-]{20,}|xox[baprs]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|ya29\.[A-Za-z0-9_-]{10,})",
    "CLAVE_PRIVADA": r"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----",
    "RUTA_PERSONAL": r"(?i)(?:[A-Z]:[\\/]+Users[\\/]|/home/[^ /]+/|/Users/[^ /]+/)",
    "CORREO": r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
    "URL_CREDENCIAL": r"https?://[^\s/@:]+:[^\s/@]+@",
    "URL_DOCUMENTO_PRIVADO": r"https?://(?:docs|drive|script)\.google\.com/(?:[^\s\"']+)",
}
IO_N8N = {"n8n-nodes-base.httpRequest", "n8n-nodes-base.telegram",
          "n8n-nodes-base.scheduleTrigger"}


class Fallo(RuntimeError):
    pass


def exigir(ok, codigo):
    if not ok:
        raise Fallo(codigo)


def inventario(con_git=False):
    mf = ROOT / MANIFIESTO
    exigir(mf.is_file() and not mf.is_symlink(), "MANIFIESTO_INVALIDO")
    lista = mf.read_text(encoding="utf-8").splitlines()
    exigir(lista == sorted(set(lista)), "MANIFIESTO_NO_CANONICO")
    for s in lista:
        p = PurePosixPath(s)
        exigir(p.as_posix() == s and not p.is_absolute()
               and all(x not in (".", "..", ".git") for x in p.parts)
               and "\\" not in s and ":" not in s and bool(p.parts), "RUTA_MANIFIESTO_INVALIDA")
    esperado = set(lista)
    exigir(MANIFIESTO in esperado, "MANIFIESTO_NO_INCLUIDO")
    dirs = {a.as_posix() for s in lista for a in PurePosixPath(s).parents
            if a.as_posix() != "."}
    vistos = set()
    for base, subdirs, nombres in os.walk(ROOT, topdown=True, followlinks=False):
        b = Path(base)
        if con_git and b == ROOT and ".git" in subdirs:
            exigir(not (ROOT / ".git").is_symlink() and not getattr(ROOT / ".git", "is_junction", lambda: False)(), "GIT_NO_DIRECTORIO")
            subdirs.remove(".git")
        for d in subdirs:
            p = b / d
            exigir(not p.is_symlink() and not getattr(p, "is_junction", lambda: False)(), "ENLACE_NO_PERMITIDO")
            exigir(p.relative_to(ROOT).as_posix() in dirs, "DIRECTORIO_FUERA_LISTA")
        for n in nombres:
            p = b / n
            exigir(not p.is_symlink() and p.is_file(), "ARCHIVO_NO_REGULAR")
            r = p.relative_to(ROOT).as_posix()
            exigir(r in esperado, "ARCHIVO_FUERA_LISTA")
            vistos.add(r)
    exigir(vistos == esperado, "FALTAN_ARCHIVOS_PERMITIDOS")
    print(f"LISTA_PERMITIDA_OK: {len(vistos)} archivos")


def texto():
    for r in (ROOT / MANIFIESTO).read_text(encoding="utf-8").splitlines():
        p = ROOT / r
        exigir(p.stat().st_size <= 300_000, f"ARCHIVO_GRANDE_NO_PREVISTO: {r}")
        try:
            s = p.read_text(encoding="utf-8")
        except UnicodeError:
            raise Fallo(f"ARCHIVO_NO_TEXTO: {r}") from None
        exigir("\0" not in s, f"ARCHIVO_BINARIO: {r}")
        for nombre, patron in PATRONES.items():
            m = re.search(patron, s)
            if m:
                linea = s.count("\n", 0, m.start()) + 1
                raise Fallo(f"PATRON_{nombre}: {r}:{linea}")
    print("PATRONES_DE_SECRETOS_OK (alcance limitado, sin mostrar coincidencias)")


def fronteras():
    def obj(r):
        return json.loads((ROOT / r).read_text(encoding="utf-8"))
    p = obj("config/demo.example.json")
    exigir(p["modo"] == "DEMO" and all(k.startswith("demo_") for k in p["cuentas"])
           and all(k.startswith("demo ") and v in p["cuentas"] for k,v in p["alias"].items()),
           "PERFIL_NO_DEMO")
    props = obj("automation/apps_script/properties.example.json")
    exigir(set(props) == {"BOT_TOKEN","SPREADSHEET_ID","OWNER_USER_ID","OWNER_CHAT_ID","BOT_ID","BOOTSTRAP_CODE"}
           and all(v == "" for v in props.values()), "PROPIEDADES_NO_VACIAS")
    env = (ROOT / ".env.example").read_text(encoding="utf-8")
    exigir([s for s in env.splitlines() if s and not s.startswith("#")] ==
           ["CITY_PROFILE=", "CITY_STATE=", "CITY_WRITE_MOUNT="], "ENV_EFECTIVO_NO_PERMITIDO")
    w = obj("automation/n8n/city.workflow.template.json")
    exigir(set(w) == {"name", "nodes", "connections", "active", "settings", "pinData"}
           and w["active"] is False and w["pinData"] == {}
           and len(w["nodes"]) == 24, "WORKFLOW_ACTIVO_O_EXPORTACION_PRIVADA")
    ids = [uuid.UUID(n["id"]) for n in w["nodes"]]
    exigir(len(set(ids)) == len(ids) and all(i.version == 5 for i in ids), "IDS_WORKFLOW_NO_SINTETICOS")
    for n in w["nodes"]:
        exigir("credentials" not in n and not n.get("retryOnFail"), "WORKFLOW_CREDENCIAL_O_REINTENTO")
        if n["type"] in IO_N8N:
            exigir(n.get("disabled") is True, "WORKFLOW_IO_HABILITADO")
        for u in re.findall(r"https?://[^\s\"'<>]+", json.dumps(n["parameters"], ensure_ascii=False)):
            exigir((urlsplit(u).hostname or "").endswith(".invalid"), "WORKFLOW_URL_NO_FICTICIA")
    gs = (ROOT / "automation/apps_script/Code.gs").read_text(encoding="utf-8")
    exigir("const DESPLIEGUE_HABILITADO = false;" in gs, "APPS_SCRIPT_DESPLIEGUE_HABILITADO")
    import tomllib
    ui = tomllib.loads((ROOT / "web/.streamlit/config.toml").read_text(encoding="utf-8"))
    exigir(ui["server"]["enableCORS"] is True and ui["server"]["enableXsrfProtection"] is True
           and ui["server"]["address"] == "127.0.0.1" and ui["browser"]["gatherUsageStats"] is False,
           "CONFIG_WEB_NO_PERMITIDA")
    print("PERFIL_Y_AUTOMATIZACIONES_SINTETICOS_OK")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--con-git", action="store_true", help="Sólo para revisión del árbol tras git init; no audita historial ni índice")
    args = parser.parse_args()
    try:
        inventario(args.con_git)
        texto()
        fronteras()
    except (Fallo, KeyError, ValueError, OSError, TypeError) as exc:
        # No mostrar valores de JSON, excepciones de librerías o rutas externas.
        print("CITY_ARBOL_FALLO:", str(exc) if isinstance(exc, Fallo) else type(exc).__name__, file=sys.stderr)
        return 1
    print("CITY_ARBOL_08R_4_VERIFICADO")
    return 0


if __name__ == "__main__":
    sys.exit(main())
