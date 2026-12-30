"""Comandos avanzados explícitos de producción. El escritor sigue siendo City04."""
import json,re,sqlite3,threading
from contextlib import closing
from datetime import timezone,timedelta
from city04.db import conectar,transaccion,canon,ahora,ErrorCity
from city04 import servicio
from registro import validar_entrada,instante,ErrorContenido,Conflicto,CAPTURA_AUTORIZADA,interpretar_linea
from reconciliacion import clave
from avisos_aclaracion import _verificar_base
import outbox

PREF=re.compile(r"^/avanzado(?: |\r?\n|$)",re.I)
from entorno_prod import DISP, TARJETAS, POR_COBRAR, POR_PAGAR, PERFIL
VERSION="avanzado-estricto-v1"
RECHAZO="avanzado-rechazo-v1"
ID=re.compile(r"[a-z][a-z0-9_-]{0,39}")
MOV=re.compile(r"(?:[0-9a-f]{12}|[0-9a-f]{64})")
def resolver_ref(c,s,i):
    ident(s,MOV,i)
    filas=c.execute("SELECT id FROM movimientos WHERE substr(id,1,?)=? LIMIT 2",(len(s),s)).fetchall()
    if len(filas)!=1:err("REFERENCIA_AMBIGUA" if filas else "REFERENCIA_INVALIDA",i)
    return filas[0][0]
def resolver_op(c,op,i):
    if "relacionado_id" in op:op["relacionado_id"]=resolver_ref(c,op["relacionado_id"],i)
    return op
LOCK=threading.RLock()
def es_avanzada(e):return bool(PREF.match(json.loads(e["texto_original_json"])))
def catalogo(c):
    _verificar_base(c)
    return PERFIL.desde09

def err(cod,i=None):raise ErrorContenido(cod,i)
def importe(s,i):
    try:n=servicio.centavos(s)
    except ErrorCity:err("IMPORTE_INVALIDO",i)
    if n<=0:err("IMPORTE_INVALIDO",i)
    return n
def cuenta(s,permitidas,i):
    if s not in permitidas:err("CUENTA_NO_ADMITIDA",i)
    return s
def ident(s,regex,i):
    if not regex.fullmatch(s):err("REFERENCIA_INVALIDA",i)
    return s
def descripcion(s,i):
    if not 1<=len(s)<=200:err("DESCRIPCION_INVALIDA",i)
    return s
def linea(s,f,i):
    a=[x.strip() for x in s.split("|")];t=a[0];nueva=None
    if t in ("GASTO","INGRESO","TRANSFERENCIA"):
        return interpretar_linea(s,f,i),None
    def largo(n):
        if len(a)!=n:err("FORMATO_AVANZADO_INVALIDO",i)
    if t in ("COMPRA_CREDITO","CARGO_INTERES_COMISION","INTERES_PAGADO","INTERES_RECIBIDO"):
        largo(4);n=importe(a[1],i)
        perm=TARJETAS if t=="COMPRA_CREDITO" else (DISP|TARJETAS if t=="CARGO_INTERES_COMISION" else DISP)
        ef={"destino" if t=="INTERES_RECIBIDO" else "origen":cuenta(a[2],perm,i)}
    elif t=="PAGO_TARJETA":
        largo(5);n=importe(a[1],i);ef={"origen":cuenta(a[2],DISP,i),"destino":cuenta(a[3],TARJETAS,i)}
    elif t in ("PRESTAMO_OTORGADO","PRESTAMO_RECIBIDO","COBRO_PRINCIPAL","ABONO_PRINCIPAL","COBRO_MIXTO","PAGO_MIXTO"):
        mixto=t in ("COBRO_MIXTO","PAGO_MIXTO");largo(6 if mixto else 5)
        n=importe(a[1],i);j=3 if mixto else 2;ob=ident(a[j+1],ID,i)
        cobrar=t in ("PRESTAMO_RECIBIDO","COBRO_PRINCIPAL","COBRO_MIXTO")
        ef={"destino" if cobrar else "origen":cuenta(a[j],DISP,i),"obligacion_id":ob}
        if mixto:ef["interes_centavos"]=importe(a[2],i)
        if t.startswith("PRESTAMO_"):
            otorgado=t=="PRESTAMO_OTORGADO"
            nueva={"id":ob,"cuenta_id":POR_COBRAR if otorgado else POR_PAGAR,"clase":"POR_COBRAR" if otorgado else "POR_PAGAR",
                   "descripcion":descripcion(a[-1],i),"principal_original":n,"fecha_origen":f}
    elif t=="DEVOLUCION":
        largo(5);n=importe(a[1],i);ef={"destino":cuenta(a[2],DISP|TARJETAS,i),"relacionado_id":ident(a[3],MOV,i)}
    else:err("FORMATO_AVANZADO_INVALIDO",i)
    return {"item":str(i),"tipo":t,"fecha":f,"descripcion":descripcion(a[-1],i),"importe_centavos":n,**ef},nueva

def plan(c,e,ref):
    ids=validar_entrada(e)
    if CAPTURA_AUTORIZADA.get() is None:raise ErrorCity("CAPTURA09_NO_AUTORIZADA")
    txt=json.loads(e["texto_original_json"]);s=PREF.sub("",txt,count=1)
    f=instante(e["fecha_mensaje_utc"]).astimezone(timezone(timedelta(hours=-5))).date().isoformat()
    if instante(e["fecha_mensaje_utc"])<instante(catalogo(c)):raise ErrorCity("FECHA_09_ANTERIOR")
    if not 1<=len(s)<=1000:err("LONGITUD_TEXTO_NO_ADMITIDA")
    ls=s.replace("\r\n","\n").split("\n")
    if not 1<=len(ls)<=10:err("NUMERO_LINEAS_NO_ADMITIDO")
    if any(not l.strip() or any(ord(x)<32 for x in l) for l in ls):err("LINEA_INVALIDA")
    origen={"fuente":"TELEGRAM","referencia":ref,"contenido":{**ids,"sender_id":e["sender_id"],"texto_original":txt,
           "fecha_mensaje_utc":e["fecha_mensaje_utc"],"fecha_recepcion_utc":e["fecha_recepcion_utc"]}}
    if ls[0].split("|")[0].strip()=="CORREGIR":
        a=[x.strip() for x in ls[0].split("|")]
        if len(a)!=4 or len(ls)>2:err("FORMATO_AVANZADO_INVALIDO",1)
        mid=resolver_ref(c,a[1],1)
        if a[2]!="CONFIRMO":err("CONFIRMACION_REQUERIDA",1)
        m=c.execute("SELECT fecha,tipo FROM movimientos WHERE id=? AND estado='CONTABILIZADO'",(mid,)).fetchone()
        if not m or m["tipo"] in ("APERTURA","REVERSION","CUOTAS"):err("REFERENCIA_NO_CORREGIBLE",1)
        reemplazo=None
        if len(ls)==2:
            op,nueva=linea(ls[1],m["fecha"],2)
            if nueva:err("ALTA_EN_CORRECCION_NO_ADMITIDA",2)
            op.pop("item");reemplazo=resolver_op(c,op,2)
        return {"accion":"corregir","origen":origen,"movimiento_id":mid,"motivo":descripcion(a[3],1),"confirmado":True,"reemplazo":reemplazo}
    ops=[];nuevas=[]
    for i,l in enumerate(ls,1):
        op,nueva=linea(l,f,i);ops.append(resolver_op(c,op,i))
        if nueva:nuevas.append(nueva)
    if len({o["id"] for o in nuevas})!=len(nuevas):err("OBLIGACION_YA_EXISTE")
    return {"accion":"registrar","origen":origen,"operaciones":ops,"nuevas_obligaciones":nuevas,"pendiente_clave":None,"evidencia_aclaracion":None}

def verificar(c,ref,p):
    """Coteja solicitud, origen, vínculos, detalles y efectos. Sin escritura."""
    r=c.execute("SELECT payload_json,resultado_json FROM solicitudes_escritura WHERE clave=?",(ref,)).fetchone()
    if not r or r[0]!=canon(p):raise Conflicto("PLAN_AVANZADO_NO_COINCIDE")
    resultado=json.loads(r[1]);oid=servicio.uid("origen","TELEGRAM",ref)
    o=c.execute("SELECT fuente,referencia_origen,contenido_original,estado_revision FROM registros_origen WHERE id=?",(oid,)).fetchone()
    assert o and tuple(o)==("TELEGRAM",ref,canon(p["origen"]["contenido"]),"ACEPTADO")
    def efectos(mid):
        return [tuple(x) for x in c.execute("SELECT cuenta_id,importe_centavos,obligacion_id,categoria_id FROM efectos WHERE movimiento_id=? ORDER BY linea",(mid,))]
    def esperado(op):
        t=op["tipo"];n=op["importe_centavos"];a=op.get("origen");b=op.get("destino");ob=op.get("obligacion_id");h=op.get("interes_centavos",0)
        def e(q,v,o=None,ca=None):return (q,v,o,ca)
        if t in ("INGRESO","INTERES_RECIBIDO"):return [e(b,n),e("sys:ingreso",-n)]
        if t in ("GASTO","INTERES_PAGADO","COMPRA_CREDITO","CARGO_INTERES_COMISION"):return [e("sys:gasto",n),e(a,-n)]
        if t in ("TRANSFERENCIA","PAGO_TARJETA"):return [e(b,n),e(a,-n)]
        if t=="PRESTAMO_OTORGADO":return [e(POR_COBRAR,n,ob),e(a,-n)]
        if t=="PRESTAMO_RECIBIDO":return [e(b,n),e(POR_PAGAR,-n,ob)]
        if t in ("COBRO_PRINCIPAL","COBRO_MIXTO"):return [e(b,n+h),e(POR_COBRAR,-n,ob)]+([e("sys:ingreso",-h)] if h else [])
        if t in ("ABONO_PRINCIPAL","PAGO_MIXTO"):return [e(POR_PAGAR,n,ob),e(a,-n-h)]+([e("sys:gasto",h)] if h else [])
        if t=="DEVOLUCION":
            cat=c.execute("SELECT categoria_id FROM efectos WHERE movimiento_id=? AND cuenta_id='sys:gasto' AND importe_centavos>0",(op["relacionado_id"],)).fetchone()[0]
            return [e(b,n),e("sys:gasto",-n,ca=cat)]
        raise RuntimeError("TIPO09_NO_VERIFICADO")
    specs=[]
    if p["accion"]=="registrar":
        for op in p["operaciones"]:specs.append((op["item"],op["tipo"],op["fecha"],op["descripcion"],op.get("relacionado_id"),None,None,esperado(op)))
        for ob in p["nuevas_obligaciones"]:
            f=c.execute("SELECT id,cuenta_id,clase,descripcion,principal_original,fecha_origen FROM obligaciones WHERE id=?",(ob["id"],)).fetchone()
            assert f and tuple(f)==tuple(ob[k] for k in ("id","cuenta_id","clase","descripcion","principal_original","fecha_origen"))
    else:
        mid=p["movimiento_id"];f=c.execute("SELECT fecha FROM movimientos WHERE id=?",(mid,)).fetchone()[0]
        specs.append(("reversion","REVERSION",f,p["motivo"],None,mid,None,[(q,-v,o,ca) for q,v,o,ca in efectos(mid)]))
        op=p["reemplazo"]
        if op:specs.append(("reemplazo",op["tipo"],op["fecha"],op["descripcion"],op.get("relacionado_id"),None,mid,esperado(op)))
    ids=[]
    for item,t,f,desc,rel,rev,reemp,ef in specs:
        mid=servicio.uid("movimiento",oid,item);ids.append(mid)
        m=c.execute("SELECT tipo,fecha,descripcion,relacionado_id,revierte_id,reemplaza_id,estado FROM movimientos WHERE id=? AND solicitud_clave=?",(mid,ref)).fetchone()
        assert m and tuple(m)==(t,f,desc,rel,rev,reemp,"CONTABILIZADO")
        assert efectos(mid)==ef
        assert [tuple(x) for x in c.execute("SELECT registro_origen_id,item,rol FROM movimiento_origen WHERE movimiento_id=?",(mid,))]==[(oid,item,"PRINCIPAL")]
    assert resultado=={"estado":"CONTABILIZADO","movimientos":ids}
    assert c.execute("SELECT count(*) FROM movimientos WHERE solicitud_clave=?",(ref,)).fetchone()[0]==len(ids)
    return len(ids)

def _salida(ref,estado,n=0,codigo=None,linea=None):
    return {"clase":"REGISTRO","resultado":estado,"resultado_ref":ref,"movimientos":n,"codigo":codigo,"linea":linea}
def _rechazar(ruta,e,ref,codigo,linea):
    with closing(conectar(ruta)) as c,transaccion(c):
        _verificar_base(c)
        assert not c.execute("SELECT 1 FROM solicitudes_escritura WHERE clave=?",(ref,)).fetchone()
        p={"codigo":codigo,"linea":linea}
        c.execute("INSERT INTO propuestas_city07_v1 VALUES(?,?,?,?,?)",(ref,canon(e),canon(p),RECHAZO,ahora()))
    return _salida(ref,"OPERACION_RECHAZADA",codigo=codigo,linea=linea)

def procesar(ruta,e,ref):
    # Un proceso backend, consumidor único; City04 conserva atomicidad contable.
    with LOCK:
        with closing(conectar(ruta,lectura=True)) as c:
            _verificar_base(c);catalogo(c)
            anterior=c.execute("SELECT entrada_json,payload_json,interprete FROM propuestas_city07_v1 WHERE clave=?",(ref,)).fetchone()
            if anterior:
                if anterior["entrada_json"]!=canon(e):raise Conflicto("IDENTIDAD09_REUTILIZADA")
                if anterior["interprete"]==RECHAZO:
                    p=json.loads(anterior["payload_json"]);return _salida(ref,"OPERACION_RECHAZADA",codigo=p["codigo"],linea=p["linea"])
                if anterior["interprete"]!=VERSION:raise Conflicto("PLAN09_INCOMPATIBLE")
        try:
            with closing(conectar(ruta,lectura=True)) as c:
                comprometido=c.execute("SELECT payload_json FROM solicitudes_escritura WHERE clave=?",(ref,)).fetchone()
                if anterior:p=json.loads(anterior["payload_json"])
                elif comprometido:
                    p=json.loads(comprometido[0])
                    ids=validar_entrada(e)
                    origen={"fuente":"TELEGRAM","referencia":ref,"contenido":{**ids,"sender_id":e["sender_id"],"texto_original":json.loads(e["texto_original_json"]),"fecha_mensaje_utc":e["fecha_mensaje_utc"],"fecha_recepcion_utc":e["fecha_recepcion_utc"]}}
                    if p.get("origen")!=origen or p.get("accion") not in ("registrar","corregir"):raise Conflicto("COMMIT09_INCOMPATIBLE")
                    verificar(c,ref,p)
                else:p=plan(c,e,ref)
        except ErrorContenido as ex:return _rechazar(ruta,e,ref,ex.codigo,ex.linea)
        try:
            with closing(conectar(ruta)) as c:
                kw={k:v for k,v in p.items() if k!="accion"}
                if p["accion"]=="registrar":servicio.registrar(c,ref,**kw)
                else:servicio.corregir(c,ref,**kw)
        except (ErrorCity,sqlite3.IntegrityError) as ex:
            with closing(conectar(ruta,lectura=True)) as c:
                if c.execute("SELECT 1 FROM solicitudes_escritura WHERE clave=?",(ref,)).fetchone():raise Conflicto("COMMIT09_INCOMPATIBLE") from ex
            if isinstance(ex,sqlite3.IntegrityError) and str(ex) not in ("UNIQUE constraint failed: obligaciones.id","UNIQUE constraint failed: obligaciones.id, obligaciones.cuenta_id"):raise
            return _rechazar(ruta,e,ref,"OBLIGACION_YA_EXISTE" if isinstance(ex,sqlite3.IntegrityError) else "REGLA_FINANCIERA_NO_ADMITIDA",None)
        with closing(conectar(ruta)) as c,transaccion(c):
            _verificar_base(c)
            n=verificar(c,ref,p)
            anterior=c.execute("SELECT entrada_json,payload_json,interprete FROM propuestas_city07_v1 WHERE clave=?",(ref,)).fetchone()
            if anterior:
                if tuple(anterior)!=(canon(e),canon(p),VERSION):raise Conflicto("PLAN09_INCOMPATIBLE")
            else:c.execute("INSERT INTO propuestas_city07_v1 VALUES(?,?,?,?,?)",(ref,canon(e),canon(p),VERSION,ahora()))
            outbox.encolar_resultado(c,{"resultado_ref":ref,"movimientos":n})
        return _salida(ref,"CONTABILIZADO",n)
