"""Backup SQLite consistente y exportación JSONL sin riesgos de fórmulas CSV."""
import json
import os
from pathlib import Path
from contextlib import closing
from .db import conectar, verificar, ErrorCity, canon, sha, MIGRACIONES

def reservar(path):
    path=Path(path)
    if not path.parent.is_dir():raise ErrorCity("Directorio privado no existe")
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    os.close(fd)
    return path

def backup(origen,destino):
    destino=reservar(destino)
    try:
        with closing(conectar(origen,lectura=True)) as src, closing(conectar(destino)) as dst:
            verificar(src); src.backup(dst); verificar(dst)
    except BaseException:
        destino.unlink(missing_ok=True)
        raise
    return {"archivo":str(destino),"sha256":sha(destino.read_bytes())}

def restaurar(origen,destino,huella):
    if not isinstance(huella,str) or sha(Path(origen).read_bytes())!=huella:
        raise ErrorCity("Huella del respaldo no coincide")
    # No sustituye base activa. Verifica copia en otro archivo y deja revisión al usuario.
    return backup(origen,destino)

def exportar(origen,directorio):
    directorio=Path(directorio);directorio.mkdir(mode=0o700,parents=False,exist_ok=False)
    hashes={}
    with closing(conectar(origen,lectura=True)) as c:
        c.execute("BEGIN")
        verificar(c)
        tablas=[r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        for t in tablas:
            nombre=t+".jsonl";p=reservar(directorio/nombre)
            # Solo nombres leídos del esquema interno, no de un usuario.
            t_sql='"'+t.replace('"','""')+'"'
            with p.open("w",encoding="utf-8") as f:
                for r in c.execute("SELECT * FROM "+t_sql+" ORDER BY rowid"):
                    f.write(canon(dict(r))+"\n")
            hashes[nombre]=sha(p.read_bytes())
        meta=reservar(directorio/"manifest.json")
        meta.write_text(canon({"formato":"jsonl","moneda":"COP","unidad":"centavos","artefactos":hashes,"version_sql":c.execute("PRAGMA user_version").fetchone()[0]})+"\n",encoding="utf-8")
        c.commit()
    return {"tablas":len(hashes),"sha256_manifest":sha(meta.read_bytes())}
