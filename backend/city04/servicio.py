"""Único escritor de operaciones. No recibe SQL ni efectos arbitrarios de canales."""
from decimal import Decimal, localcontext
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import re
from collections import defaultdict
from .db import ErrorCity, ahora, canon, fecha, monto, sha, transaccion, MAX_CENTAVOS

DISPONIBLES = {"EFECTIVO", "BANCO", "BILLETERA", "AHORRO"}
I, G, P = "sys:ingreso", "sys:gasto", "sys:patrimonio"

def exigir(condicion, mensaje):
    if not condicion:
        raise ErrorCity(mensaje)

def texto(v):
    exigir(type(v) is str and bool(v.strip()), "Texto/identificador requerido")
    return v

def centavos(v):
    """Entrada humana decimal sin separadores de miles; exactitud, no float."""
    exigir(type(v) is str and bool(re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?",v)), "Decimal COP exacto, hasta dos decimales")
    ent,_,dec=v.partition(".")
    # Limitar antes, y usar contexto local de precisión suficiente (nunca redondear).
    exigir(len(ent.lstrip("0"))<=14 and len(ent)<=100,"Monto fuera de rango")
    with localcontext() as ctx:
        ctx.prec=120
        return monto(int(Decimal(v)*100),cero=True)

def uid(*partes):
    return sha(canon(list(partes)).encode())

def _fila(c,sql,args=()):
    r=c.execute(sql,args).fetchone()
    exigir(r is not None,"Referencia inexistente")
    return dict(r)

def _campos(o, requeridos, opcionales=()):
    exigir(type(o) is dict and set(requeridos)<=set(o)<=set(requeridos)|set(opcionales),"Campos requeridos o desconocidos")

def _pedido(c,clave,payload,accion):
    texto(clave)
    cuerpo=canon(payload)
    with transaccion(c):
        r=c.execute("SELECT payload_json,resultado_json FROM solicitudes_escritura WHERE clave=?",(clave,)).fetchone()
        if r:
            exigir(r[0]==cuerpo,"Conflicto idempotente: clave ya usada con otro payload")
            import json
            return json.loads(r[1])
        resultado=accion()
        c.execute("INSERT INTO solicitudes_escritura VALUES(?,?,?,?)",(clave,cuerpo,ahora(),canon(resultado)))
        return resultado

def _cuenta(c,id,tipos=None):
    r=_fila(c,"SELECT * FROM cuentas WHERE id=?",(texto(id),))
    exigir(r["permite_movimientos"]==1 and r["activa"]==1,"Cuenta no contabilizable")
    if tipos: exigir(r["tipo"] in tipos,"Cuenta incompatible con operacion")
    return r

def _obligacion(c,id,cuenta=None,clases=None):
    r=_fila(c,"SELECT * FROM obligaciones WHERE id=?",(texto(id),))
    exigir(r["estado"]=="ACTIVA","Obligacion no validada")
    if cuenta: exigir(r["cuenta_id"]==cuenta,"Obligacion de otra cuenta")
    if clases: exigir(r["clase"] in clases,"Clase de obligacion incompatible")
    return r

def _nueva_obligacion(c,o):
    _campos(o,["id","cuenta_id","clase","descripcion"],["contraparte","principal_original","fecha_origen","fecha_vencimiento","estado"])
    _cuenta(c,o["cuenta_id"])
    for k in ["id","descripcion"]: texto(o[k])
    for k in ["fecha_origen","fecha_vencimiento"]:
        if o.get(k) is not None: fecha(o[k])
    if o.get("principal_original") is not None: monto(o["principal_original"],cero=True)
    c.execute("""INSERT INTO obligaciones(id,cuenta_id,clase,descripcion,contraparte,principal_original,fecha_origen,fecha_vencimiento,estado)
        VALUES(?,?,?,?,?,?,?,?,?)""",(*(o.get(k) for k in ["id","cuenta_id","clase","descripcion","contraparte","principal_original","fecha_origen","fecha_vencimiento"]),o.get("estado","ACTIVA")))

def configurar(c,clave,*,cuentas=(),categorias=(),obligaciones=(),presupuestos=()):
    """Altas catalogo. Nuevas obligaciones pueden tambien darse de alta en un lote de registro."""
    payload={"accion":"configurar","cuentas":list(cuentas),"categorias":list(categorias),"obligaciones":list(obligaciones),"presupuestos":list(presupuestos)}
    def hacer():
        for a in payload["cuentas"]:
            exigir(not c.execute("SELECT 1 FROM corte").fetchone(),"Alta de cuentas despues del corte requiere procedimiento verificado futuro")
            _campos(a,["id","nombre","clase","tipo"],["padre_id","permite_movimientos","activa"])
            texto(a["id"]);texto(a["nombre"]);exigir(not a["id"].startswith("sys:"),"Identificador reservado")
            exigir(a["clase"] in ("ACTIVO","PASIVO"),"Solo cuentas reales de activo/pasivo")
            c.execute("""INSERT INTO cuentas(id,nombre,clase,tipo,cuenta_padre_id,permite_movimientos,activa,fecha_creacion)
                         VALUES(?,?,?,?,?,?,?,?)""",(a["id"],a["nombre"],a["clase"],a["tipo"],a.get("padre_id"),a.get("permite_movimientos",1),a.get("activa",1),ahora()))
        for a in payload["categorias"]:
            _campos(a,["id","nombre","tipo"],["padre_id"])
            c.execute("INSERT INTO categorias(id,nombre,tipo,padre_id) VALUES(?,?,?,?)",(texto(a["id"]),texto(a["nombre"]),a["tipo"],a.get("padre_id")))
        for o in payload["obligaciones"]: _nueva_obligacion(c,o)
        for p in payload["presupuestos"]:
            _campos(p,["categoria_id","periodo","limite_centavos"])
            fecha(p["periodo"]+"-01")
            c.execute("INSERT INTO presupuestos VALUES(?,?,?)",(p["categoria_id"],p["periodo"],monto(p["limite_centavos"],cero=True)))
        return {"estado":"CONFIGURADO"}
    return _pedido(c,clave,payload,hacer)

def _bogota():
    try:return ZoneInfo("America/Bogota")
    except ZoneInfoNotFoundError:
        # Windows sin base IANA: el proyecto solo trabaja con fechas modernas, desde 2023.
        return timezone(timedelta(hours=-5),name="America/Bogota (UTC-05)")

def _observacion(v,fecha_corte):
    try:
        instante=datetime.fromisoformat(v)
        exigir(instante.utcoffset() is not None,"Observacion requiere instante con zona")
    except (TypeError,ValueError):
        raise ErrorCity("Observacion requiere instante ISO con zona") from None
    exigir(instante.astimezone(_bogota()).date().isoformat()==fecha_corte,"Verificacion debe corresponder al cierre local")
    return instante.astimezone(timezone.utc).isoformat()

def _origen(c,origen):
    _campos(origen,["fuente","referencia","contenido"])
    exigir(origen["fuente"] in ("MANUAL","TELEGRAM"),"Origen operativo requerido")
    ref=texto(origen["referencia"]); id=uid("origen",origen["fuente"],ref)
    exigir(origen["contenido"] is not None,"Contenido original requerido")
    datos=canon(origen["contenido"])
    r=c.execute("SELECT contenido_original,estado_revision FROM registros_origen WHERE id=?",(id,)).fetchone()
    if r:
        exigir(tuple(r)==(datos,"ACEPTADO"),"Conflicto de origen")
    else:
        c.execute("""INSERT INTO registros_origen(id,fuente,referencia_origen,contenido_original,fecha_ingestion_utc,estado_revision,motivo_revision)
        VALUES(?,?,?,?,?,'ACEPTADO','VALIDADO_POR_SERVICIO')""",(id,origen["fuente"],ref,datos,ahora()))
    return id

def _insertar(c,clave,id,tipo,fecha_op,desc,efectos,origen_id,item,*,categoria=None,rel=None,rev=None,reemp=None,evidencia_id=None):
    """Efectos son tuplas (cuenta, importe firmado, obligación, categoría); solo interno."""
    exigir(2<=len(efectos)<=500 and sum(e[1] for e in efectos)==0,"Partida no balanceada")
    for _,v,_,_ in efectos: monto(abs(v))
    c.execute("""INSERT INTO movimientos(id,solicitud_clave,tipo,fecha,creado_utc,descripcion,categoria_id,relacionado_id,revierte_id,reemplaza_id)
                 VALUES(?,?,?,?,?,?,?,?,?,?)""",(id,clave,tipo,fecha_op,ahora(),desc,categoria,rel,rev,reemp))
    c.executemany("INSERT INTO efectos(movimiento_id,linea,cuenta_id,importe_centavos,obligacion_id,categoria_id) VALUES(?,?,?,?,?,?)",
                  [(id,i,*e) for i,e in enumerate(efectos,1)])
    c.execute("INSERT INTO movimiento_origen VALUES(?,?,?,'PRINCIPAL')",(id,origen_id,item))
    if evidencia_id:c.execute("INSERT INTO movimiento_origen VALUES(?,?,?,'EVIDENCIA')",(id,evidencia_id,item))
    c.execute("UPDATE movimientos SET estado='CONTABILIZADO' WHERE id=?",(id,))
    return id

def _mov(c,id):
    return _fila(c,"SELECT * FROM movimientos WHERE id=? AND estado='CONTABILIZADO'",(texto(id),))

def _activo(c,id):
    m=_mov(c,id)
    exigir(m["tipo"]!="REVERSION" and not c.execute("SELECT 1 FROM movimientos WHERE revierte_id=? AND estado='CONTABILIZADO'",(id,)).fetchone(),"Movimiento ya revertido o no corregible")
    return m

def _saldo_obligaciones_valido(c):
    # Valida saldos naturales al final de cada fecha económica, incluidas correcciones.
    saldos=defaultdict(int); cuentas=defaultdict(int); grupos=defaultdict(list)
    for r in c.execute("""SELECT e.obligacion_id,e.cuenta_id,m.fecha,e.importe_centavos,c.clase,c.tipo
       FROM efectos e JOIN movimientos m ON m.id=e.movimiento_id JOIN cuentas c ON c.id=e.cuenta_id
       WHERE m.estado='CONTABILIZADO' AND (c.clase='PASIVO' OR c.tipo='PRESTAMOS_POR_COBRAR') ORDER BY m.fecha"""):
        grupos[r["fecha"]].append(r)
    ob_cuenta={r["id"]:r["cuenta_id"] for r in c.execute("SELECT id,cuenta_id FROM obligaciones")}
    for f,rs in sorted(grupos.items()):
        for r in rs:
            delta=r["importe_centavos"]*(1 if r["clase"]=="ACTIVO" else -1)
            cuentas[r["cuenta_id"]]+=delta
            if r["obligacion_id"] is not None:saldos[r["obligacion_id"]]+=delta
        exigir(all(s>=0 for s in saldos.values()),"Sobreabono o saldo negativo de obligacion: requiere revision")
        detalle=defaultdict(int)
        for o,s in saldos.items():detalle[ob_cuenta[o]]+=s
        exigir(all(v>=detalle[a] for a,v in cuentas.items()),"Pago excede saldo sin asignar o pasivo: requiere desglose/revision")

def _devoluciones_validas(c):
    # Verifica límites de devoluciones aún vigentes y que el gasto no haya sido revertido.
    rs=c.execute("""SELECT m.id,m.relacionado_id FROM movimientos m
       WHERE m.tipo='DEVOLUCION' AND m.estado='CONTABILIZADO' AND NOT EXISTS
       (SELECT 1 FROM movimientos x WHERE x.revierte_id=m.id AND x.estado='CONTABILIZADO')""")
    tot=defaultdict(int)
    for r in rs:
        orig=_activo(c,r["relacionado_id"])
        m=_mov(c,r["id"])
        exigir(orig["fecha"]<=m["fecha"],"Devolucion anterior al gasto")
        tot[orig["id"]]+=sum(-x[0] for x in c.execute("SELECT importe_centavos FROM efectos WHERE movimiento_id=? AND cuenta_id=?",(r["id"],G)))
    for id,v in tot.items():
        original=sum(x[0] for x in c.execute("SELECT importe_centavos FROM efectos WHERE movimiento_id=? AND cuenta_id=?",(id,G)))
        exigir(0<v<=original,"Devolucion excede gasto original")

def abrir(c,clave,*,fecha_corte,evidencia,verificaciones,confirmado,origen):
    """Corte inclusivo local. Una verificación por cuenta y por obligación existente."""
    payload=dict(accion="abrir",fecha_corte=fecha_corte,evidencia=evidencia,verificaciones=verificaciones,confirmado=confirmado,origen=origen)
    def hacer():
        fecha(fecha_corte); texto(evidencia); exigir(confirmado is True,"Apertura requiere confirmacion")
        exigir(not c.execute("SELECT 1 FROM corte").fetchone(),"Ya existe corte activo")
        exigir(type(verificaciones) is list,"Verificaciones requeridas")
        reales={r["id"]:dict(r) for r in c.execute("SELECT * FROM cuentas WHERE clase IN ('ACTIVO','PASIVO') AND activa=1 AND permite_movimientos=1")}
        obligs={r["id"]:dict(r) for r in c.execute("SELECT * FROM obligaciones WHERE estado='ACTIVA'")}
        exigir(bool(reales),"Debe existir al menos una cuenta verificable")
        vs={}; obs={}
        for v in verificaciones:
            _campos(v,["cuenta_id","saldo_centavos","fecha_observacion","referencia_evidencia"],["obligacion_id"])
            a=v["cuenta_id"];o=v.get("obligacion_id");s=v["saldo_centavos"]
            exigir(a in reales,"Cuenta no verificable")
            exigir(type(s) is int and abs(s)<=MAX_CENTAVOS,"Saldo exacto requerido")
            exigir(reales[a]["clase"]=="ACTIVO" or s>=0,"Pasivo natural negativo: requiere revision")
            _observacion(v["fecha_observacion"],fecha_corte)
            texto(v["referencia_evidencia"])
            if o:
                exigir(o in obligs and obligs[o]["cuenta_id"]==a and s>=0 and o not in obs,"Obligacion no verificable o repetida")
                obs[o]=s
            else:
                exigir(a not in vs,"Cuenta repetida");vs[a]=s
        exigir(set(vs)==set(reales) and set(obs)==set(obligs),"Faltan saldos verificados de cuenta u obligacion")
        efectos=[]
        for a,r in reales.items():
            detalles=[(o,s) for o,s in obs.items() if obligs[o]["cuenta_id"]==a]
            total=sum(s for _,s in detalles);saldo=vs[a]
            if detalles:
                exigir(0<=total<=saldo,"Detalle supera saldo verificado")
            resto=saldo-total
            if r["tipo"]=="PRESTAMOS_POR_COBRAR": exigir(resto==0,"Falta detalle de activo por cobrar")
            signo=1 if r["clase"]=="ACTIVO" else -1
            efectos += [(a,signo*s,o,None) for o,s in detalles if s]
            if resto: efectos.append((a,signo*resto,None,None))
        neto=sum(e[1] for e in efectos)
        if neto: efectos.append((P,-neto,None,None))
        id=uid("apertura",clave) if efectos else None
        limite=datetime.combine(date.fromisoformat(fecha_corte),time.max,tzinfo=_bogota()).astimezone(timezone.utc).isoformat()
        c.execute("INSERT INTO corte(id,fecha,fecha_hora_utc,evidencia,creado_utc,apertura_id) VALUES(1,?,?,?,?,?)",(fecha_corte,limite,evidencia,ahora(),id))
        for v in verificaciones:
            c.execute("""INSERT INTO verificaciones_saldo VALUES(?,1,?,?,?,?,?,'VERIFICADO')""",
                (uid("verificacion",v["cuenta_id"],v.get("obligacion_id")),v["cuenta_id"],v.get("obligacion_id"),v["saldo_centavos"],_observacion(v["fecha_observacion"],fecha_corte),v["referencia_evidencia"]))
        o=_origen(c,origen)
        if efectos: _insertar(c,clave,id,"APERTURA",fecha_corte,evidencia,efectos,o,"apertura")
        _saldo_obligaciones_valido(c)
        return {"estado":"CONTABILIZADO","apertura_id":id}
    return _pedido(c,clave,payload,hacer)

def _efectos(c,op):
    _campos(op,["tipo","fecha","descripcion","importe_centavos"],["origen","destino","obligacion_id","categoria_id","relacionado_id","interes_centavos","confirmado","sentido","cuotas"])
    t=op["tipo"];f=fecha(op["fecha"]);texto(op["descripcion"]);n=monto(op["importe_centavos"])
    a=op.get("origen");b=op.get("destino");o=op.get("obligacion_id");cat=op.get("categoria_id")
    rel=op.get("relacionado_id")
    exigir(not rel or t=="DEVOLUCION","Vinculo solo para devolucion")
    exigir(o is None or t in ("PRESTAMO_OTORGADO","PRESTAMO_RECIBIDO","COBRO_PRINCIPAL","ABONO_PRINCIPAL","COBRO_MIXTO","PAGO_MIXTO","COMPRA_CREDITO","CUOTAS","PAGO_TARJETA","DEVOLUCION"),"Obligacion no aplica")
    exigir("interes_centavos" not in op or t in ("COBRO_MIXTO","PAGO_MIXTO"),"Interes requiere desglose mixto")
    exigir("cuotas" not in op or t=="CUOTAS","Calendario solo en cuotas")
    exigir("sentido" not in op or t=="AJUSTE","Sentido solo para ajuste")
    exigir(c.execute("SELECT 1 FROM corte WHERE fecha<?",(f,)).fetchone() is not None,"Evento hasta fecha de corte: solo historial/revision")
    def cf(id,tipos=DISPONIBLES):
        return _cuenta(c,id,tipos)["id"]
    def e(id,v,ob=None,ca=None): return (id,v,ob,ca)
    if t in ("INGRESO","INTERES_RECIBIDO"):
        exigir(a is None,"Origen no aplica"); es=[e(cf(b),n),e(I,-n,ca=cat)]
    elif t in ("GASTO","INTERES_PAGADO"):
        exigir(b is None,"Destino no aplica"); es=[e(G,n,ca=cat),e(cf(a),-n)]
    elif t in ("TRANSFERENCIA","AHORRO_SEPARADO"):
        exigir(a!=b,"Transferencia propia exige cuentas distintas")
        es=[e(cf(b,{"AHORRO"} if t=="AHORRO_SEPARADO" else DISPONIBLES),n),e(cf(a),-n)]
    elif t in ("PRESTAMO_OTORGADO","PRESTAMO_RECIBIDO","COBRO_PRINCIPAL","ABONO_PRINCIPAL","COBRO_MIXTO","PAGO_MIXTO"):
        cobrar=t in ("COBRO_PRINCIPAL","COBRO_MIXTO"); otorgar=t=="PRESTAMO_OTORGADO"; recibir=t=="PRESTAMO_RECIBIDO"
        ob=_obligacion(c,o,clases={"POR_COBRAR"} if cobrar or otorgar else {"POR_PAGAR"}); q=ob["cuenta_id"]
        h=monto(op.get("interes_centavos")) if t in ("COBRO_MIXTO","PAGO_MIXTO") else 0
        total=monto(n+h)
        if otorgar: exigir(b in (None,q),"Destino de obligacion incorrecto");es=[e(cf(q,{"PRESTAMOS_POR_COBRAR"}),n,o),e(cf(a),-n)]
        elif cobrar: exigir(a in (None,q),"Origen de obligacion incorrecto");es=[e(cf(b),total),e(cf(q,{"PRESTAMOS_POR_COBRAR"}),-n,o)]
        elif recibir: exigir(a in (None,q),"Origen de obligacion incorrecto");es=[e(cf(b),n),e(cf(q,{"DEUDAS_POR_PAGAR"}),-n,o)]
        else: exigir(b in (None,q),"Destino de obligacion incorrecto");es=[e(cf(q,{"DEUDAS_POR_PAGAR"}),n,o),e(cf(a),-total)]
        if h: es.append(e(I,-h,ca=cat) if cobrar else e(G,h,ca=cat))
    elif t in ("COMPRA_CREDITO","CUOTAS","CARGO_INTERES_COMISION"):
        exigir(b is None,"Destino no aplica")
        q=cf(a,{"TARJETA","DEUDAS_POR_PAGAR"} if t!="CARGO_INTERES_COMISION" else DISPONIBLES|{"TARJETA","DEUDAS_POR_PAGAR"})
        if o: _obligacion(c,o,q,{"COMPRA_CREDITO"})
        if t=="CUOTAS":
            exigir(o and type(op.get("cuotas")) is list and op["cuotas"],"Cuotas documentadas requieren obligacion y calendario")
            suma=0
            for i,cuota in enumerate(op["cuotas"],1):
                _campos(cuota,["vencimiento","principal_centavos"],["interes_centavos","otros_cargos_centavos"])
                v=fecha(cuota["vencimiento"]);exigir(v>=f,"Cuota anterior a compra")
                principal=monto(cuota["principal_centavos"],cero=True);suma+=principal
                interes=cuota.get("interes_centavos");cargos=cuota.get("otros_cargos_centavos")
                if interes is not None:monto(interes,cero=True)
                if cargos is not None:monto(cargos,cero=True)
                c.execute("INSERT INTO cuotas VALUES(?,?,?,?,?,?)",(o,i,v,principal,interes,cargos))
            exigir(suma==n,"Principal programado no coincide con compra")
        es=[e(G,n,ca=cat),e(q,-n,o)]
    elif t=="PAGO_TARJETA":
        q=cf(b,{"TARJETA","DEUDAS_POR_PAGAR"})
        if o:_obligacion(c,o,q,{"COMPRA_CREDITO"})
        es=[e(q,n,o),e(cf(a),-n)]
    elif t=="DEVOLUCION":
        exigir(a is None and rel,"Devolucion exige gasto original")
        m=_activo(c,rel);exigir(m["fecha"]<=f,"Devolucion anterior al gasto")
        g=list(c.execute("SELECT categoria_id,importe_centavos FROM efectos WHERE movimiento_id=? AND cuenta_id=? AND importe_centavos>0",(rel,G)))
        exigir(len(g)==1,"Devolucion requiere gasto original identificable")
        exigir(cat is None or cat==g[0][0],"Categoria debe ser la original")
        cat=g[0][0];q=cf(b,DISPONIBLES|{"TARJETA","DEUDAS_POR_PAGAR"})
        if _cuenta(c,q)["clase"]=="PASIVO":
            original=c.execute("SELECT obligacion_id FROM efectos WHERE movimiento_id=? AND cuenta_id=? AND importe_centavos<0",(rel,q)).fetchone()
            exigir(original is not None and o==original[0],"Devolucion a pasivo debe corresponder al gasto original")
        else: exigir(o is None,"Obligacion no aplica en reembolso a disponible")
        es=[e(q,n,o),e(G,-n,ca=cat)]
    elif t=="AJUSTE":
        exigir(op.get("confirmado") is True and op.get("sentido") in ("AUMENTA","DISMINUYE"),"Ajuste documentado requiere confirmacion y sentido")
        exigir(a is None,"Indicar cuenta en destino")
        q=cf(b,DISPONIBLES);signo=1 if op["sentido"]=="AUMENTA" else -1
        es=[e(q,signo*n),e(P,-signo*n)]
    else: raise ErrorCity("Tipo no permitido; use apertura/correccion separadas")
    if cat is not None:
        exigir(any(x[3]==cat for x in es),"Categoria no corresponde a ingreso/gasto")
        exigir(_fila(c,"SELECT activa FROM categorias WHERE id=?",(cat,))["activa"]==1,"Categoria inactiva")
    return es,cat

def registrar(c,clave,*,origen,operaciones,nuevas_obligaciones=(),pendiente_clave=None,evidencia_aclaracion=None):
    """Lote todo-o-nada. items explícitos, nunca redefinir índices en reintentos."""
    ops=list(operaciones);nuevas=list(nuevas_obligaciones)
    payload=dict(accion="registrar",origen=origen,operaciones=ops,nuevas_obligaciones=nuevas,pendiente_clave=pendiente_clave,evidencia_aclaracion=evidencia_aclaracion)
    def hacer():
        exigir(0<len(ops)<=100,"Lote vacio o demasiado grande")
        oid=_origen(c,origen);aclaracion_id=None
        if pendiente_clave is not None:
            r=_fila(c,"SELECT origen_json,estado_actual FROM v_pendientes_operativos WHERE clave=?",(pendiente_clave,))
            exigir(r["estado_actual"]=="PENDIENTE" and r["origen_json"]==canon(origen),"Pendiente resuelto u origen diferente")
            exigir(evidencia_aclaracion is not None,"Falta origen de aclaracion")
            aclaracion_id=_origen(c,evidencia_aclaracion)
            exigir(aclaracion_id!=oid,"Aclaracion debe ser otro origen")
        else: exigir(evidencia_aclaracion is None,"Aclaracion sin pendiente")
        for o in nuevas: _nueva_obligacion(c,o)
        ids=[];items=set()
        for op0 in ops:
            op=dict(op0);item=texto(op.pop("item",None));exigir(item not in items,"Item repetido");items.add(item)
            es,cat=_efectos(c,op)
            id=uid("movimiento",oid,item)
            ids.append(_insertar(c,clave,id,op["tipo"],op["fecha"],op["descripcion"],es,oid,item,categoria=cat,rel=op.get("relacionado_id"),evidencia_id=aclaracion_id))
        _saldo_obligaciones_valido(c);_devoluciones_validas(c)
        if pendiente_clave is not None:c.execute("INSERT INTO resoluciones_pendientes VALUES(?,?,?,?)",(pendiente_clave,clave,aclaracion_id,ahora()))
        return {"estado":"CONTABILIZADO","movimientos":ids}
    return _pedido(c,clave,payload,hacer)

def corregir(c,clave,*,origen,movimiento_id,motivo,confirmado,reemplazo=None):
    payload=dict(accion="corregir",origen=origen,movimiento_id=movimiento_id,motivo=motivo,confirmado=confirmado,reemplazo=reemplazo)
    def hacer():
        exigir(confirmado is True,"Correccion requiere confirmacion");texto(motivo)
        orig=_activo(c,movimiento_id)
        exigir(orig["tipo"]!="APERTURA","Apertura requiere procedimiento independiente")
        exigir(orig["tipo"]!="CUOTAS","Correccion de calendario de cuotas requiere revision manual del modelo")
        oid=_origen(c,origen);rid=uid("movimiento",oid,"reversion")
        es=[(r["cuenta_id"],-r["importe_centavos"],r["obligacion_id"],r["categoria_id"]) for r in c.execute("SELECT * FROM efectos WHERE movimiento_id=? ORDER BY linea",(movimiento_id,))]
        _insertar(c,clave,rid,"REVERSION",orig["fecha"],motivo,es,oid,"reversion",rev=movimiento_id)
        ids=[rid]
        if reemplazo is not None:
            es,cat=_efectos(c,reemplazo);id=uid("movimiento",oid,"reemplazo")
            ids.append(_insertar(c,clave,id,reemplazo["tipo"],reemplazo["fecha"],reemplazo["descripcion"],es,oid,"reemplazo",categoria=cat,rel=reemplazo.get("relacionado_id"),reemp=movimiento_id))
        _saldo_obligaciones_valido(c);_devoluciones_validas(c)
        return {"estado":"CONTABILIZADO","movimientos":ids}
    return _pedido(c,clave,payload,hacer)

def guardar_pendiente(c,clave,*,origen,propuesta,motivo):
    """Recepción local de propuesta incompleta. Resolución por nueva solicitud validada."""
    texto(clave);texto(motivo)
    datos=(canon(origen),canon(propuesta),motivo)
    with transaccion(c):
        exigir(not c.execute("SELECT 1 FROM solicitudes_escritura WHERE clave=?",(clave,)).fetchone(),"Clave ya contabilizada; no pendiente")
        r=c.execute("SELECT origen_json,propuesta_json,motivo FROM pendientes_operativos WHERE clave=?",(clave,)).fetchone()
        if r: exigir(tuple(r)==datos,"Conflicto idempotente en pendiente")
        else: c.execute("INSERT INTO pendientes_operativos VALUES(?,?,?,?,?,'PENDIENTE')",(clave,*datos,ahora()))
    return {"estado":"PENDIENTE"}
