"""Consumidor unificado de producción; uso exclusivo tras autorización de API."""
import hashlib,json,os,re,secrets
from pathlib import Path
from contextlib import closing,contextmanager
from datetime import datetime,timezone,timedelta
from city04.db import conectar,transaccion,canon,ErrorCity
from registro import CAPTURA_AUTORIZADA,BOT_DEMO,CHAT_DEMO,Conflicto,instante,validar_entrada
from reconciliacion import IDENTIDAD,clave
from avisos_aclaracion import _verificar_base
from entrada import prevalidar_entrada,registrar_entrada,guardar_revision,confirmar_entrada
import outbox,consultas_cola07
import avanzadas09
import ia10

TABLA="captura_city08_v1"
ID=re.compile(r"[1-9][0-9]{0,15}")
PREF_CONSULTA=re.compile(r"^/consulta(?: |$)",re.I)
PREF_REGISTRO=re.compile(r"^/registro(?: |\r?\n|$)",re.I)
PREF_RESPUESTA=re.compile(r"^\s*/?aclarar\b",re.I)
PREF_MOV=re.compile(r"^(?:GASTO|INGRESO|TRANSFERENCIA)(?:\s*\||\s|$)")

def config_path(ruta):
    from entorno_prod import estado_dir
    p=estado_dir(ruta)/"captura_demo.json"
    if p.is_symlink():raise ErrorCity("CONFIG_CAPTURA_INVALIDA")
    return p
def digest(d):return hashlib.sha256(canon(d).encode()).hexdigest()
def _config(d):
    if type(d) is not dict or set(d)!={"entorno","bot","chat","desde"} or d["entorno"]!="ENSAYO_INTEGRACION":raise ErrorCity("CONFIG_CAPTURA_INVALIDA")
    for k in ("bot","chat"):
        if type(d[k]) is not str or not ID.fullmatch(d[k]) or int(d[k])>9007199254740991 or d[k] in (BOT_DEMO,CHAT_DEMO):raise ErrorCity("CONFIG_CAPTURA_INVALIDA")
    if (d["bot"],d["chat"])!=("123456789","123456788"):raise ErrorCity("CONFIG_CAPTURA_INVALIDA")
    from entorno_prod import PERFIL
    if instante(d["desde"])<instante(PERFIL.desde09):raise ErrorCity("CONFIG_CAPTURA_INVALIDA")
    return d
def configurar(ruta,bot,chat,desde):
    with closing(conectar(ruta,lectura=True)) as c:_verificar_base(c)
    d=_config({"entorno":"ENSAYO_INTEGRACION","bot":bot,"chat":chat,"desde":desde})
    # No cambiar ventana/identidad de un ensayo ya iniciado.
    p=config_path(ruta)
    if not p.exists() and activada(ruta):raise ErrorCity("CAPTURA_EXISTENTE_NO_RECONFIGURAR")
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w",encoding="utf-8") as f:
        f.write(canon(d));f.flush();os.fsync(f.fileno())
    return d
def configuracion(ruta):
    try:return _config(json.loads(config_path(ruta).read_text(encoding="utf-8")))
    except (OSError,ValueError) as exc:raise ErrorCity("CAPTURA_NO_CONFIGURADA") from exc

def activada(ruta):
    if config_path(ruta).exists():return True
    p=consultas_cola07.lateral(ruta)
    if not p.exists():return False
    with closing(conectar(p,lectura=True)) as c:
        return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(TABLA,)).fetchone())

@contextmanager
def _autorizacion(ruta):
    d=configuracion(ruta)
    with closing(conectar(ruta,lectura=True)) as c:_verificar_base(c)
    token=CAPTURA_AUTORIZADA.set((d["bot"],d["chat"]))
    try:yield d
    finally:CAPTURA_AUTORIZADA.reset(token)

def _entrada(d,cfg,ahora):
    ids=validar_entrada(d,callback=True)
    t,r=instante(d["fecha_mensaje_utc"]),instante(d["fecha_recepcion_utc"])
    if t<instante(cfg["desde"]) or r<t or r>ahora+timedelta(minutes=2):raise ErrorCity("FECHA_CAPTURA_NO_ADMITIDA")
    from interaccion11 import comando
    txt=comando(d)
    if PREF_CONSULTA.match(txt):clase="CONSULTA"
    elif PREF_RESPUESTA.match(txt):clase="RESPUESTA"
    elif PREF_REGISTRO.match(txt) or PREF_MOV.match(txt) or avanzadas09.PREF.match(txt) or ia10.PREF.match(txt):clase="REGISTRO"
    else:raise ErrorCity("CAPTURA_NO_ES_COMANDO")
    return clave(ids),clase

def _abrir(ruta):
    c=consultas_cola07._abrir(ruta)
    c.execute("""CREATE TABLE IF NOT EXISTS captura_city08_v1(
        ref TEXT PRIMARY KEY, scope TEXT NOT NULL, update_id TEXT NOT NULL UNIQUE,
        entrada_sha TEXT NOT NULL, clase TEXT NOT NULL CHECK(clase IN ('CONSULTA','REGISTRO','RESPUESTA')),
        resultado_json TEXT CHECK(resultado_json IS NULL OR json_valid(resultado_json)),
        rechazo_estado TEXT CHECK(rechazo_estado IS NULL OR rechazo_estado IN ('ENVIANDO','ENVIADA','INCIERTA')),
        lease_id TEXT UNIQUE, lease_hasta TEXT, telegram_message_id TEXT UNIQUE
    ) STRICT""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS captura08_inmutable BEFORE UPDATE OF ref,scope,update_id,entrada_sha,clase ON captura_city08_v1
      BEGIN SELECT RAISE(ABORT,'Admisión inmutable'); END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS captura08_resultado_inmutable BEFORE UPDATE OF resultado_json ON captura_city08_v1
      WHEN OLD.resultado_json IS NOT NULL AND NEW.resultado_json IS NOT OLD.resultado_json
      BEGIN SELECT RAISE(ABORT,'Resultado inmutable'); END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS captura08_no_borrar BEFORE DELETE ON captura_city08_v1
      BEGIN SELECT RAISE(ABORT,'Admisión inmutable'); END""")
    return c

def _fila(c,ref,cfg):
    r=c.execute("SELECT * FROM captura_city08_v1 WHERE ref=?",(ref,)).fetchone()
    if r is None or r["scope"]!=digest(cfg):raise Conflicto("ADMISION_NO_COMPATIBLE")
    return r

def _admision(ruta,d,cfg,ref,clase):
    with closing(_abrir(ruta)) as c,transaccion(c):
        r=c.execute("SELECT * FROM captura_city08_v1 WHERE ref=?",(ref,)).fetchone()
        if r is not None:
            if (r["scope"],r["update_id"],r["entrada_sha"],r["clase"])!=(digest(cfg),d["update_id"],digest(d),clase):raise Conflicto("IDENTIDAD_CAPTURA_YA_USADA")
            return json.loads(r["resultado_json"]) if r["resultado_json"] else None
        if c.execute("SELECT 1 FROM captura_city08_v1 WHERE update_id=?",(d["update_id"],)).fetchone():raise Conflicto("UPDATE_YA_USADO")
        # No reclasificar ni reutilizar resultados de una versión anterior.
        qref="consulta:v1:"+ref.split(":")[-1]
        if c.execute("SELECT 1 FROM consultas_envio_v1 WHERE ref=?",(qref,)).fetchone():raise Conflicto("CONSULTA_ANTERIOR")
        with closing(conectar(ruta,lectura=True)) as f:
            if any(f.execute(q,(ref,)).fetchone() for q in (
                "SELECT 1 FROM propuestas_city07_v1 WHERE clave=?",
                "SELECT 1 FROM solicitudes_escritura WHERE clave=?",
                "SELECT 1 FROM pendientes_operativos WHERE clave=?",
                "SELECT 1 FROM registros_origen WHERE fuente='TELEGRAM' AND referencia_origen=?")):
                raise Conflicto("ORIGEN_ANTERIOR")
        c.execute("INSERT INTO captura_city08_v1(ref,scope,update_id,entrada_sha,clase) VALUES(?,?,?,?,?)",
                  (ref,digest(cfg),d["update_id"],digest(d),clase))
    return None

def _guardar(ruta,ref,cfg,o):
    with closing(_abrir(ruta)) as c,transaccion(c):
        r=_fila(c,ref,cfg)
        if r["resultado_json"] is not None:
            if r["resultado_json"]!=canon(o):raise Conflicto("RESULTADO_CAPTURA_CAMBIO")
        else:c.execute("UPDATE captura_city08_v1 SET resultado_json=? WHERE ref=?",(canon(o),ref))
    return o

def _resultado(clase,r,ref):
    estado=r["estado"]
    if estado not in ("CONTABILIZADO","REQUIERE_ACLARACION","RESPUESTA_RECHAZADA") or r["resultado_ref"]!=ref:raise Conflicto("RESULTADO_CAPTURA_NO_CONFIRMADO")
    n=r["movimientos"]
    if type(n) is not int or (not 1<=n<=10 if estado=="CONTABILIZADO" else n!=0):raise Conflicto("MOVIMIENTOS_NO_CONFIRMADOS")
    return {"clase":clase,"resultado":estado,"resultado_ref":ref,"movimientos":n,
            "codigo":r.get("codigo"),"linea":r.get("linea")}

def _financiero(ruta,e,clase,ref):
    if clase=="REGISTRO" and ia10.es_ia(e):return ia10.procesar(ruta,e,ref)
    if clase=="REGISTRO" and avanzadas09.es_avanzada(e):return avanzadas09.procesar(ruta,e,ref)
    r=prevalidar_entrada(ruta,e)
    if r["estado"] in ("SIN_RESULTADO","PROPUESTA_PERSISTIDA"):r=registrar_entrada(ruta,e)
    elif r["estado"] in ("ACLARACION_NECESARIA","RESPUESTA_REVISION_NECESARIA"):r=guardar_revision(ruta,e)
    o=_resultado(clase,r,ref)
    # Reconciliación exacta posterior al commit, encola sin duplicar.
    if o["resultado"]=="CONTABILIZADO":
        confirm=confirmar_entrada(ruta,e)
        if confirm["resultado_ref"]!=ref:raise Conflicto("CONFIRMACION_NO_COINCIDE")
    return o

def _tabla(o):
    return {"CONTABILIZADO":outbox.TABLA,"REQUIERE_ACLARACION":outbox.TABLA_AVISOS}.get(o["resultado"])

def _rechazo_mensaje(o):
    linea=f" Revisa la línea {o['linea']}." if o["linea"] is not None else ""
    if o["resultado"]=="OPERACION_RECHAZADA":
        return ("City — Operacion no admitida\nEntorno: ENSAYO_INTEGRACION\n\n"+f"Código: {o['codigo']}.{linea}\nNingún movimiento fue contabilizado. Revisa los datos y envía un nuevo comando /avanzado. No edites el anterior.")
    return ("City — Respuesta no admitida\nEntorno: ENSAYO_INTEGRACION\n\n"
            f"Código: {o['codigo']}.{linea}\n"
            "Ningún movimiento de esta respuesta fue contabilizado. Si corresponde, envía una nueva respuesta ACLARAR con el lote completo. No edites el mensaje anterior.")

def _rechazo(ruta,cfg,ref,o,ahora):
    with closing(_abrir(ruta)) as c,transaccion(c):
        r=_fila(c,ref,cfg)
        estado=r["rechazo_estado"]
        if estado is None:
            lease=secrets.token_hex(16);vence=outbox.utc(ahora+timedelta(seconds=120))
            c.execute("UPDATE captura_city08_v1 SET rechazo_estado='ENVIANDO',lease_id=?,lease_hasta=? WHERE ref=?",(lease,vence,ref))
            return {"estado":"RECLAMADA","intentos":1,"telegram_message_id":None,"lease_id":lease,"lease_hasta_utc":vence,"mensaje":ia10.mensaje(ruta,ref) if o["resultado"].startswith("IA_") else _rechazo_mensaje(o)}
        if estado=="ENVIANDO":
            if r["lease_hasta"]>outbox.utc(ahora):estado="EN_CURSO"
            else:
                estado="INCIERTA"
                c.execute("UPDATE captura_city08_v1 SET rechazo_estado='INCIERTA' WHERE ref=?",(ref,))
        return {"estado":estado,"intentos":1,"telegram_message_id":r["telegram_message_id"]}

def _marcar_rechazo(ruta,cfg,ref,d):
    with closing(_abrir(ruta)) as c,transaccion(c):
        r=_fila(c,ref,cfg);estado=r["rechazo_estado"];mid=d.get("telegram_message_id")
        if r["lease_id"]!=d["lease_id"]:raise Conflicto("LEASE_INCORRECTO")
        if estado==d["tipo"] and r["telegram_message_id"]==mid:pass
        elif estado=="ENVIANDO" or (estado=="INCIERTA" and d["tipo"]=="ENVIADA"):
            if mid and c.execute("SELECT 1 FROM captura_city08_v1 WHERE telegram_message_id=? AND ref<>?",(mid,ref)).fetchone():raise Conflicto("RECIBO_REUTILIZADO")
            c.execute("UPDATE captura_city08_v1 SET rechazo_estado=?,telegram_message_id=? WHERE ref=?",(d["tipo"],mid,ref))
        else:raise Conflicto("MARCA_INCOMPATIBLE")
        return {"estado":d["tipo"],"intentos":1,"telegram_message_id":mid}

def _salida(ref,o,r):
    estado=r["estado"]
    if estado=="ENVIANDO":estado="EN_CURSO"
    if estado not in ("RECLAMADA","EN_CURSO","ENVIADA","INCIERTA","ERROR_FINAL"):
        raise Conflicto("ENTREGA_CAPTURA_NO_CONFIRMADA")
    if r["intentos"]!=1:raise Conflicto("INTENTOS_CAPTURA_NO_VALIDOS")
    s={"entorno":"ENSAYO_INTEGRACION","entrada_ref":ref,**o,"solo_lectura":o["clase"]=="CONSULTA",
       "entrega":estado,"intentos":r["intentos"],"telegram_message_id":r.get("telegram_message_id")}
    if estado=="RECLAMADA":
        s.update({k:r[k] for k in ("mensaje","lease_id","lease_hasta_utc")})
    return s

def procesar(ruta,e,*,reloj=None):
    ahora=reloj or datetime.now(timezone.utc)
    with _autorizacion(ruta) as cfg:
        ref,clase=_entrada(e,cfg,ahora)
        o=_admision(ruta,e,cfg,ref,clase)
        if clase=="CONSULTA":
            r=consultas_cola07.reclamar(ruta,e,reloj=ahora)
            nuevo={"clase":clase,"resultado":r["resultado"],"resultado_ref":r["resultado_ref"],"movimientos":0,
                   "codigo":"CONSULTA_INVALIDA" if r["resultado"]=="CONSULTA_INVALIDA" else None,"linea":None}
            o=_guardar(ruta,ref,cfg,nuevo)
        else:
            if o is None:o=_guardar(ruta,ref,cfg,_financiero(ruta,e,clase,ref))
            tabla=_tabla(o)
            if tabla:
                r=outbox.reclamar(ruta,{},reloj=ahora,_tabla=tabla,_guardia=_verificar_base,_ref=ref)
                if r["estado"]=="ENVIANDO":r=dict(r,estado="RECLAMADA")
                elif r["estado"]=="SIN_PENDIENTES":
                    with closing(conectar(ruta,lectura=True)) as c:r=outbox.salida(outbox.fila(c,ref,tabla))
            else:r=_rechazo(ruta,cfg,ref,o,reloj or datetime.now(timezone.utc))
        return _salida(ref,o,r)

def marcar(ruta,d,*,reloj=None):
    if type(d) is not dict or d.get("tipo") not in ("ENVIADA","INCIERTA"):raise ErrorCity("MARCA_INVALIDA")
    campos={"entrada_ref","resultado_ref","lease_id","tipo"}|({"telegram_message_id"} if d["tipo"]=="ENVIADA" else set())
    if set(d)!=campos or type(d["entrada_ref"]) is not str or not outbox.REF.fullmatch(d["entrada_ref"]) or type(d["lease_id"]) is not str or not outbox.TOKEN.fullmatch(d["lease_id"]):raise ErrorCity("MARCA_INVALIDA")
    if d["tipo"]=="ENVIADA" and (type(d["telegram_message_id"]) is not str or not outbox.ID.fullmatch(d["telegram_message_id"])):raise ErrorCity("RECIBO_INVALIDO")
    ref=d["entrada_ref"]
    with _autorizacion(ruta) as cfg:
        with closing(_abrir(ruta)) as c:
            f=_fila(c,ref,cfg)
            if not f["resultado_json"]:raise Conflicto("RESULTADO_NO_CONFIRMADO")
            o=json.loads(f["resultado_json"])
        if d["resultado_ref"]!=o["resultado_ref"]:raise Conflicto("REFERENCIA_NO_COINCIDE")
        marca={k:v for k,v in d.items() if k!="entrada_ref"}
        if o["clase"]=="CONSULTA":r=consultas_cola07.marcar(ruta,marca,reloj=reloj)
        elif _tabla(o):r=outbox.marcar(ruta,marca,reloj=reloj,_tabla=_tabla(o),_guardia=_verificar_base)
        else:r=_marcar_rechazo(ruta,cfg,ref,d)
        return _salida(ref,o,r)
