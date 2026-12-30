"""Consultas parametrizadas. Los resultados monetarios siempre son enteros centavos."""
from collections import defaultdict
from datetime import date
from .db import ErrorCity, fecha

def corte(c):
    r=c.execute("SELECT fecha FROM corte WHERE estado='ACTIVO'").fetchone()
    return r[0] if r else None

def saldos(c,hasta):
    fecha(hasta)
    f=corte(c)
    cuentas=[dict(r) for r in c.execute("SELECT id,nombre,clase,tipo FROM cuentas WHERE clase IN ('ACTIVO','PASIVO') AND permite_movimientos=1 AND activa=1 ORDER BY id")]
    if f is None or hasta<f:
        return {"estado":"SIN_APERTURA_AL_PERIODO","corte":f,"hasta":hasta,"cuentas":[dict(a,saldo_centavos=None) for a in cuentas],"activos_centavos":None,"pasivos_centavos":None,"patrimonio_centavos":None}
    tot=defaultdict(int)
    for r in c.execute("SELECT cuenta_id,importe_centavos FROM v_efectos_contabilizados WHERE fecha<=?",(hasta,)):tot[r[0]]+=r[1]
    datos=[dict(a,saldo_centavos=tot[a["id"]]*(1 if a["clase"]=="ACTIVO" else -1)) for a in cuentas]
    A=sum(a["saldo_centavos"] for a in datos if a["clase"]=="ACTIVO")
    P=sum(a["saldo_centavos"] for a in datos if a["clase"]=="PASIVO")
    return {"estado":"OPERATIVO_DESDE_CORTE","corte":f,"hasta":hasta,"cuentas":datos,"activos_centavos":A,"pasivos_centavos":P,"patrimonio_centavos":A-P}

def _periodo(desde,hasta):
    if fecha(desde)>fecha(hasta):raise ErrorCity("Intervalo invertido")

def ingresos_gastos(c,desde,hasta):
    _periodo(desde,hasta)
    f=corte(c)
    base={"universo":"OPERATIVO","desde":desde,"hasta":hasta,"corte":f}
    if f is None or hasta<=f:
        return dict(base,estado="SIN_COBERTURA_OPERATIVA",ingresos_centavos=None,gastos_centavos=None,n=None)
    # El período anterior al corte no se imputa como cero.
    i=g=n=0
    for r in c.execute("""SELECT clase,importe_centavos FROM v_efectos_contabilizados
       WHERE fecha BETWEEN ? AND ? AND clase IN ('INGRESO','GASTO')""",(desde,hasta)):
        if r[0]=="INGRESO":i-=r[1]
        else:g+=r[1]
        n+=1
    return dict(base,estado="PARCIAL_POR_CORTE" if desde<=f else "REGISTRADO_OPERATIVO_NO_CERTIFICA_COMPLETITUD",ingresos_centavos=i,gastos_centavos=g,n=n)

def historial_bruto(c,desde,hasta):
    _periodo(desde,hasta)
    f=corte(c)
    # No mezclar hechos del mismo período con el libro operativo. La historia completa
    # puede consultarse independientemente; indicar solapamiento explícito.
    n=i=g=0
    for r in c.execute("SELECT tipo_confirmado,importe_centavos FROM v_historial_bruto WHERE fecha_observada BETWEEN ? AND ?",(desde,hasta)):
        n+=1
        if r[0]=="INGRESO":i+=r[1]
        else:g+=r[1]
    return {"universo":"HISTORICO_BRUTO_INCOMPLETO","desde":desde,"hasta":hasta,
            "estado":"OBSERVACIONES" if n else "SIN_OBSERVACIONES_AGREGABLES",
            "completitud_certificada":False,"n":n,"ingresos_centavos":i if n else None,
            "gastos_centavos":g if n else None,"solapamiento_periodo_operativo":bool(f and hasta>f)}

def obligaciones(c,hasta):
    fecha(hasta)
    base=saldos(c,hasta)
    if base["activos_centavos"] is None:
        return {"estado":base["estado"],"obligaciones":[],"diferencias":None}
    tot=defaultdict(int);mov=set()
    for r in c.execute("SELECT obligacion_id,importe_centavos,clase FROM v_efectos_contabilizados WHERE obligacion_id IS NOT NULL AND fecha<=?",(hasta,)):
        tot[r[0]]+=r[1]*(1 if r[2]=="ACTIVO" else -1);mov.add(r[0])
    verificados={r[0] for r in c.execute("SELECT obligacion_id FROM verificaciones_saldo WHERE obligacion_id IS NOT NULL")}
    obs=[];detalle=defaultdict(int)
    for r in c.execute("SELECT * FROM obligaciones ORDER BY id"):
        d=dict(r)
        if r["id"] not in mov|verificados:continue # no saldo inventado
        s=tot[r["id"]];detalle[r["cuenta_id"]]+=s
        obs.append(dict(d,saldo_centavos=s,estado_saldo="LIQUIDADA" if s==0 else "ACTIVA",
            calendario=[dict(x) for x in c.execute("SELECT * FROM cuotas WHERE obligacion_id=? ORDER BY numero",(r["id"],))]))
    diferencias=[{"cuenta_id":a["id"],"saldo_sin_desglose_centavos":a["saldo_centavos"]-detalle[a["id"]]} for a in base["cuentas"] if a["clase"]=="PASIVO" or a["tipo"]=="PRESTAMOS_POR_COBRAR"]
    return {"estado":"OPERATIVO","obligaciones":obs,"diferencias":diferencias}

def presupuesto(c,periodo):
    fecha(periodo+"-01")
    f=corte(c)
    out=[]
    for p in c.execute("SELECT * FROM presupuestos WHERE periodo=? ORDER BY categoria_id",(periodo,)):
        ids={r[0] for r in c.execute("""WITH RECURSIVE hijos(id) AS (SELECT ? UNION SELECT c.id FROM categorias c JOIN hijos h ON c.padre_id=h.id) SELECT id FROM hijos""",(p["categoria_id"],))}
        g=sum(r[1] for r in c.execute("SELECT categoria_id,importe_centavos FROM v_efectos_contabilizados WHERE substr(fecha,1,7)=? AND clase='GASTO'",(periodo,)) if r[0] in ids)
        out.append(dict(p,gasto_neto_centavos=g if f and periodo>=f[:7] else None,completitud_certificada=False,ejecucion={"numerador":g,"denominador":p["limite_centavos"]} if f and periodo>=f[:7] and p["limite_centavos"]>0 else None))
    return out
