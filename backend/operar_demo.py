"""Administración local exclusiva de demo; ninguna ruta HTTP habilita escritura."""
import os
from contextlib import closing
from pathlib import Path
from city04.db import conectar, verificar, canon, ErrorCity
from entorno_prod import verificar_base, huella_logica, marca, autorizacion_path, escritura_autorizada
import registro, outbox, avisos_aclaracion

def previa(ruta,copia):
    if Path(ruta).is_symlink() or Path(copia).is_symlink():raise ErrorCity("BASE_DEMO_INVALIDA")
    if os.path.samefile(ruta,copia):
        raise ErrorCity("RESPALDO_DEMO_NO_INDEPENDIENTE")
    with closing(conectar(ruta,lectura=True)) as c, closing(conectar(copia,lectura=True)) as b:
        c.execute("BEGIN");b.execute("BEGIN")
        verificar_base(c);verificar_base(b);verificar(c);verificar(b)
        if huella_logica(c)!=huella_logica(b):raise ErrorCity("BASE_DIFIERE_DEL_RESPALDO")
        return {"entorno":"ENSAYO_INTEGRACION","base_intacta":True,"integridad_sqlite":True,"escritura_bloqueada":not escritura_autorizada(ruta)}

def activar(ruta,copia):
    if os.environ.get("CITY_WRITE_MOUNT")!="1":raise ErrorCity("MONTAJE_SOLO_LECTURA")
    p=autorizacion_path(ruta)
    if os.path.lexists(p):raise ErrorCity("AUTORIZACION_EXISTENTE")
    previa(ruta,copia)
    h=marca(ruta)
    if input("Autorizar escritura exclusivamente en demo. Escribe AUTORIZO DEMO: ")!="AUTORIZO DEMO":
        raise SystemExit("NO_AUTORIZADO")
    with closing(conectar(ruta)) as c:
        verificar_base(c);registro.inicializar_adaptador(c);outbox.inicializar(c);avisos_aclaracion.inicializar(c);verificar(c)
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w",encoding="utf-8") as f:
        f.write(canon({"autorizacion":h}));f.flush();os.fsync(f.fileno())
    print("ESCRITURA_DEMO_AUTORIZADA")
