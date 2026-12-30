"""Proyecciones de lectura. No crea asientos ni altera las reglas City04."""
from collections import defaultdict
from datetime import date, timedelta
import base64, hashlib, hmac, json, calendar
from city04 import consultas
from contrato08 import SolicitudInvalida, CursorObsoleto

TIPOS = ("INGRESO","GASTO","TRANSFERENCIA","COMPRA_CREDITO","PAGO_TARJETA",
    "PRESTAMO_OTORGADO","PRESTAMO_RECIBIDO","COBRO_PRINCIPAL","ABONO_PRINCIPAL",
    "INTERES_PAGADO","INTERES_RECIBIDO","CARGO_INTERES_COMISION","DEVOLUCION","AJUSTE",
    "REVERSION","AHORRO_SEPARADO","COBRO_MIXTO","PAGO_MIXTO","CUOTAS")
USOS = ("ANALITICO_BRUTO","SOLO_DESCRIPTIVO","PENDIENTE","EXCLUIDO")
HIST_TIPOS=("INGRESO","GASTO","CARGO_INTERES_COMISION","AJUSTE","ABONO_PRINCIPAL",
    "COBRO_PRINCIPAL","DEVOLUCION","INTERES_PAGADO","PAGO_TARJETA","PRESTAMO_OTORGADO",
    "PRESTAMO_RECIBIDO","TRANSFERENCIA")
OPCIONALES={
    "MOVIMIENTOS":{"tipo","cuenta_id","categoria_id","sin_categoria","texto","limite","cursor"},
    "HISTORIAL_FILAS":{"uso","tipo","limite","cursor"},
}
MAX_FILAS=50000

def invalidar():
    raise SolicitudInvalida("SOLICITUD_INVALIDA")

def validar_extra(nombre,p):
    p=dict(p)
    if nombre in ("MOVIMIENTOS","HISTORIAL_FILAS"):
        p.setdefault("limite",25)
        p.setdefault("cursor",None)
        if type(p["limite"]) is not int or not 1<=p["limite"]<=100: invalidar()
        if p["cursor"] is not None and (type(p["cursor"]) is not str or not 1<=len(p["cursor"])<=1024): invalidar()
        for k in OPCIONALES[nombre]-{"limite","cursor","sin_categoria"}:
            if k in p and (type(p[k]) is not str or not 1<=len(p[k])<=100): invalidar()
        if "tipo" in p and p["tipo"] not in (TIPOS if nombre=="MOVIMIENTOS" else HIST_TIPOS): invalidar()
        if "uso" in p and p["uso"] not in USOS: invalidar()
        if "sin_categoria" in p and (type(p["sin_categoria"]) is not bool or ("categoria_id" in p and p["sin_categoria"])): invalidar()
    if nombre.startswith("SERIES_"):
        if p["granularidad"] not in ("DIA","MES"): invalidar()
        if nombre=="SERIES_IG" and p["universo"] not in ("OPERATIVO","HISTORICO"): invalidar()
        a,b=date.fromisoformat(p["desde"]),date.fromisoformat(p["hasta"])
        if p["granularidad"]=="DIA" and (b-a).days>=366: invalidar()
        if p["granularidad"]=="MES" and (b.year-a.year)*12+b.month-a.month>=120: invalidar()
    return p

def tramos(desde,hasta,granularidad):
    a,b=date.fromisoformat(desde),date.fromisoformat(hasta)
    while a<=b:
        fin=a if granularidad=="DIA" else a.replace(day=calendar.monthrange(a.year,a.month)[1])
        fin=min(fin,b)
        yield a.isoformat(),fin.isoformat()
        a=fin+timedelta(days=1)

def series_ig(c,p):
    hist=p["universo"]=="HISTORICO"
    f=consultas.historial_bruto if hist else consultas.ingresos_gastos
    filas=[f(c,a,b) for a,b in tramos(p["desde"],p["hasta"],p["granularidad"])]
    total=f(c,p["desde"],p["hasta"])
    if not hist:
        i,g=total["ingresos_centavos"],total["gastos_centavos"]
        total["resultado_neto_centavos"]=i-g if i is not None and g is not None else None
    return {"universo":"HISTORICO_BRUTO_INCOMPLETO" if hist else "OPERATIVO",
            "desde":p["desde"],"hasta":p["hasta"],"granularidad":p["granularidad"],
            "total":total,"puntos":filas}

def series_patrimonio(c,p):
    corte=consultas.corte(c)
    fechas={b for _,b in tramos(p["desde"],p["hasta"],p["granularidad"])}
    if corte and p["desde"]<=corte<=p["hasta"]: fechas.add(corte)
    puntos=[]
    for fecha in sorted(fechas):
        r=consultas.saldos(c,fecha)
        puntos.append({k:r[k] for k in ("hasta","estado","activos_centavos","pasivos_centavos","patrimonio_centavos")} | {"apertura":fecha==corte})
    return {"universo":"OPERATIVO","desde":p["desde"],"hasta":p["hasta"],"puntos":puntos}

def categorias_ig(c,p):
    total=consultas.ingresos_gastos(c,p["desde"],p["hasta"])
    grupos=defaultdict(lambda: [0,0,0])
    if total["n"] is not None:
        for r in c.execute("""SELECT v.clase,v.importe_centavos,v.categoria_id,cat.nombre
            FROM v_efectos_contabilizados v LEFT JOIN categorias cat ON cat.id=v.categoria_id
            WHERE v.fecha BETWEEN ? AND ? AND v.clase IN ('INGRESO','GASTO')""",(p["desde"],p["hasta"])):
            g=grupos[(r["categoria_id"],r["nombre"] or "Sin clasificar")]
            g[0 if r["clase"]=="INGRESO" else 1]+= -r["importe_centavos"] if r["clase"]=="INGRESO" else r["importe_centavos"]
            g[2]+=1
    filas=[{"categoria_id":k[0],"nombre":k[1],"ingresos_centavos":v[0],"gastos_centavos":v[1],"n":v[2]}
        for k,v in sorted(grupos.items(),key=lambda x:(x[0][1],x[0][0] or ""))]
    if total["n"] is not None and any(sum(row[k] for row in filas)!=total[k] for k in ("ingresos_centavos","gastos_centavos","n")):
        raise RuntimeError("PROYECCION_INCONSISTENTE")
    return {"universo":"OPERATIVO","total":total,"categorias":filas}

def canon(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()

def codificar(d,key):
    bruto=canon(d)
    firma=hmac.digest(key,bruto,"sha256")
    return base64.urlsafe_b64encode(bruto+firma).decode().rstrip("=")

def decodificar(s,key):
    try:
        if any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_" for c in s): invalidar()
        raw=base64.b64decode(s+"="*(-len(s)%4),altchars=b"-_",validate=True)
        if len(raw)<=32: invalidar()
        b,mac=raw[:-32],raw[-32:]
        if not hmac.compare_digest(mac,hmac.digest(key,b,"sha256")): invalidar()
        d=json.loads(b)
        if type(d) is not dict or set(d)!={"f","r","i"} or type(d["i"]) is not int or d["i"]<0: invalidar()
        return d
    except (ValueError,TypeError,UnicodeError):
        invalidar()

def pagina(nombre,p,filas,key):
    if not isinstance(key,bytes) or len(key)<32: raise RuntimeError("CURSOR_NO_CONFIGURADO")
    if len(filas)>MAX_FILAS: invalidar()
    fh=hashlib.sha256(canon([nombre,{k:v for k,v in p.items() if k!="cursor"}])).hexdigest()
    rev=hashlib.sha256(canon(filas)).hexdigest()
    offset=0
    if p["cursor"]:
        d=decodificar(p["cursor"],key)
        if d["f"]!=fh: invalidar()
        if d["r"]!=rev: raise CursorObsoleto("CURSOR_OBSOLETO")
        offset=d["i"]
        if offset>=len(filas): invalidar()
    fin=offset+p["limite"]
    siguiente=codificar({"f":fh,"r":rev,"i":fin},key) if fin<len(filas) else None
    return {"filas":filas[offset:fin],"total":len(filas),"desde_fila":offset+1 if filas else 0,
            "hasta_fila":min(fin,len(filas)),"limite":p["limite"],"cursor_siguiente":siguiente}

def movimientos(c,p,key):
    filtros=["m.estado='CONTABILIZADO'","m.tipo<>'APERTURA'","m.fecha BETWEEN ? AND ?"]
    args=[p["desde"],p["hasta"]]
    for field,table in (("cuenta_id","cuentas"),("categoria_id","categorias")):
        if field in p:
            if not c.execute(f"SELECT 1 FROM {table} WHERE id=?",(p[field],)).fetchone(): invalidar()
            filtros.append(f"EXISTS(SELECT 1 FROM efectos e WHERE e.movimiento_id=m.id AND e.{field}=?)")
            args.append(p[field])
    if p.get("sin_categoria"):
        filtros.append("""EXISTS(SELECT 1 FROM efectos e JOIN cuentas c ON c.id=e.cuenta_id
          WHERE e.movimiento_id=m.id AND c.clase IN ('INGRESO','GASTO') AND e.categoria_id IS NULL)""")
    if "tipo" in p: filtros.append("m.tipo=?");args.append(p["tipo"])
    sql="""SELECT m.id,m.tipo,m.fecha,m.creado_utc,m.descripcion,m.relacionado_id,m.revierte_id,m.reemplaza_id
        FROM movimientos m WHERE """+" AND ".join(filtros)+" ORDER BY m.fecha DESC,m.creado_utc DESC,m.id DESC LIMIT ?"
    base=list(c.execute(sql,(*args,MAX_FILAS+1)))
    if len(base)>MAX_FILAS: invalidar()
    filas=[]
    n_efectos=0
    for r in base:
        if "texto" in p and p["texto"].casefold() not in r["descripcion"].casefold(): continue
        d=dict(r)
        d["efectos"]=[dict(x) for x in c.execute("""SELECT e.linea,e.cuenta_id,c.nombre AS cuenta,c.clase,e.obligacion_id,
                e.categoria_id,cat.nombre AS categoria,e.importe_centavos FROM efectos e
                JOIN cuentas c ON c.id=e.cuenta_id LEFT JOIN categorias cat ON cat.id=e.categoria_id
                WHERE e.movimiento_id=? ORDER BY e.linea""",(r["id"],))]
        n_efectos+=len(d["efectos"])
        if n_efectos>100000: invalidar()
        for clase,campo,signo in (("INGRESO","ingresos_centavos",-1),("GASTO","gastos_centavos",1)):
            vs=[signo*e["importe_centavos"] for e in d["efectos"] if e["clase"]==clase]
            d[campo]=sum(vs) if vs else None
        for e in d["efectos"]:
            e["variacion_saldo_centavos"]=(e["importe_centavos"]*(1 if e["clase"]=="ACTIVO" else -1)
                if e["clase"] in ("ACTIVO","PASIVO") else None)
        filas.append(d)
    base=consultas.ingresos_gastos(c,p["desde"],p["hasta"])
    return {"universo":"OPERATIVO","estado":base["estado"],"corte":base["corte"],
            "desde":p["desde"],"hasta":p["hasta"],"incluye_apertura":False,
            **pagina("MOVIMIENTOS",p,filas,key)}

def historial_filas(c,p,key):
    filtros=["h.fecha_observada BETWEEN ? AND ?"];args=[p["desde"],p["hasta"]]
    if "uso" in p: filtros.append("u.uso_analitico=?");args.append(p["uso"])
    if "tipo" in p: filtros.append("h.tipo_confirmado=?");args.append(p["tipo"])
    sql="""SELECT h.id,h.tipo_confirmado,h.importe_centavos,h.fecha_observada,h.fecha_estimada,h.periodo_nominal,h.descripcion,
       h.estado_validacion,u.uso_analitico,r.referencia_origen
       FROM historial_analitico h JOIN uso_analitico u USING(registro_origen_id)
       JOIN registros_origen r ON r.id=h.registro_origen_id WHERE """+" AND ".join(filtros)+" ORDER BY h.fecha_observada DESC,h.id DESC LIMIT ?"
    filas=[]
    for r in c.execute(sql,(*args,MAX_FILAS+1)):
        d=dict(r);ref=json.loads(d.pop("referencia_origen"))
        if type(ref) is not list or len(ref)!=3: raise RuntimeError("PROCEDENCIA_INVALIDA")
        # Solo localizador, no contenido_original/manifest/payload.
        d["procedencia"]={"archivo":str(ref[0]).replace("\\","/").rsplit("/",1)[-1],"hoja":ref[1],"celda":ref[2]}
        filas.append(d)
    return {"universo":"HISTORICO_BRUTO_INCOMPLETO","desde":p["desde"],"hasta":p["hasta"],
            "completitud_certificada":False,"sin_fecha_observada_excluidas":True,
            **pagina("HISTORIAL_FILAS",p,filas,key)}

def cobertura(c,p):
    def contar(cond,args):
        datos=dict(c.execute("""SELECT u.uso_analitico,count(*) FROM historial_analitico h
           JOIN uso_analitico u USING(registro_origen_id) WHERE """+cond+" GROUP BY u.uso_analitico",args))
        return {u:datos.get(u,0) for u in USOS}
    periodo=contar("h.fecha_observada BETWEEN ? AND ?",(p["desde"],p["hasta"]))
    sin_fecha=contar("h.fecha_observada IS NULL",())
    estimadas=contar("h.fecha_observada IS NULL AND h.fecha_estimada IS NOT NULL",())
    puntos=[]
    for a,b in tramos(p["desde"],p["hasta"],"MES"):
        usos=contar("h.fecha_observada BETWEEN ? AND ?",(a,b))
        puntos.append({"desde":a,"hasta":b,"usos":usos,"n_observaciones":sum(usos.values()),
                       "estado":"OBSERVACIONES_AGREGABLES" if usos["ANALITICO_BRUTO"] else "SIN_OBSERVACIONES_AGREGABLES"})
    return {"universo":"HISTORICO_BRUTO_INCOMPLETO","desde":p["desde"],"hasta":p["hasta"],
            "completitud_certificada":False,"usos_periodo_observado":periodo,
            "sin_fecha_observada_global":sin_fecha,"con_fecha_estimada_global":estimadas,
            "usos_globales":contar("1=1",()),"meses":puntos,"corte":consultas.corte(c)}
