"""Consultas deterministas de producción. No utiliza agente ni escribe en SQLite."""
from contextlib import closing
from datetime import date,datetime,timezone,timedelta
import re
from city04 import consultas
from city04.db import conectar,fecha,ErrorCity
from avisos_aclaracion import _verificar_base
from entorno_prod import PERFIL

BOGOTA=timezone(timedelta(hours=-5))
MAX_FILAS=10
MAX_TEXTO=150
AYUDA="SALDOS [AAAA-MM-DD]; SALDO cuenta [AAAA-MM-DD]; RESUMEN|INGRESOS|GASTOS MES|HOY|AAAA-MM-DD AAAA-MM-DD; MOVIMIENTOS [1-10] [AAAA-MM-DD AAAA-MM-DD]; HISTORICO AAAA-MM-DD AAAA-MM-DD; OBLIGACIONES [AAAA-MM-DD]"
def _err(): raise ErrorCity("CONSULTA_INVALIDA")
def _fecha(v,hoy):
    fecha(v)
    if v>hoy: _err()
    return v
def _periodo(tokens,hoy):
    if tokens==["MES"]:return hoy[:7]+"-01",hoy
    if tokens==["HOY"]:return hoy,hoy
    if len(tokens)!=2:_err()
    a,b=(_fecha(t,hoy) for t in tokens)
    if a>b:_err()
    return a,b

def interpretar(d,hoy):
    if type(d) is not dict or set(d)!={"comando"}:_err()
    s=d["comando"]
    if type(s) is not str or not 1<=len(s)<=MAX_TEXTO or any(ord(c)<32 or ord(c)>126 for c in s):_err()
    p=s.strip().split()
    if not p:_err()
    t=p.pop(0).upper()
    # Deliberadamente no se aceptan fechas implícitas fuera de estos comandos.
    if t in ("AYUDA","MENU") and not p:return {"tipo":t}
    if t=="OBLIGACIONES" and len(p)<=1:return {"tipo":t,"hasta":_fecha(p[0],hoy) if p else hoy}
    if t=="SALDOS" and len(p)<=1:return {"tipo":t,"hasta":_fecha(p[0],hoy) if p else hoy}
    if t=="SALDO" and len(p) in (1,2):
        if not re.fullmatch(r"[a-z0-9_-]{1,40}",p[0]):_err()
        return {"tipo":t,"cuenta":p[0],"hasta":_fecha(p[1],hoy) if len(p)==2 else hoy}
    if t in ("RESUMEN","INGRESOS","GASTOS","HISTORICO"):
        a,b=_periodo([x.upper() for x in p] or (["MES"] if t!="HISTORICO" else []),hoy)
        return {"tipo":t,"desde":a,"hasta":b}
    if t=="MOVIMIENTOS":
        n=MAX_FILAS
        if p and re.fullmatch(r"[0-9]+",p[0]):
            if not re.fullmatch(r"(?:[1-9]|10)",p[0]):_err()
            n=int(p.pop(0))
        a,b=_periodo([x.upper() for x in p],hoy) if p else ("0001-01-01",hoy)
        return {"tipo":t,"limite":n,"desde":a,"hasta":b}
    _err()

def _movimientos(c,q):
    f=consultas.corte(c)
    base={"universo":"OPERATIVO","corte":f,"desde":q["desde"],"hasta":q["hasta"],"limite":q["limite"]}
    if f is None or q["hasta"]<=f:
        return dict(base,estado="SIN_COBERTURA_OPERATIVA",movimientos=[],hay_mas=False)
    # Orden estable: la fecha económica precede a la fecha de registro.
    filas=c.execute("""SELECT id,tipo,fecha,descripcion FROM movimientos
        WHERE estado='CONTABILIZADO' AND tipo<>'APERTURA' AND fecha>? AND fecha BETWEEN ? AND ?
        ORDER BY fecha DESC,creado_utc DESC,id DESC LIMIT ?""",
        (f,q["desde"],q["hasta"],q["limite"]+1)).fetchall()
    ms=[]
    for m in filas[:q["limite"]]:
        ef=[dict(r) for r in c.execute("""SELECT e.cuenta_id,c.clase,e.importe_centavos
          FROM efectos e JOIN cuentas c ON c.id=e.cuenta_id WHERE e.movimiento_id=?
          ORDER BY e.linea""",(m["id"],))]
        corto=m["id"][:12]
        n=c.execute("SELECT count(*) FROM movimientos WHERE substr(id,1,12)=?",(corto,)).fetchone()[0]
        ms.append({"referencia":corto if n==1 else m["id"],"id":m["id"],"fecha":m["fecha"],"tipo":m["tipo"],"descripcion":m["descripcion"],"efectos":ef})
    return dict(base,estado="PARCIAL_POR_CORTE" if q["desde"]<=f else "REGISTRADO_OPERATIVO_NO_CERTIFICA_COMPLETITUD",movimientos=ms,hay_mas=len(filas)>q["limite"])

def _cop(v):
    if v is None:return "No disponible"
    n=abs(v);a,b=divmod(n,100)
    return ("-" if v<0 else "")+"$"+format(a,",").replace(",",".")+","+f"{b:02d}"+" COP"

def _limpio(v):
    return " ".join(str(v).split())[:90]

def _mensaje(q,r):
    t=q["tipo"]
    l=["City — Consulta financiera","Entorno: ENSAYO_INTEGRACION · Solo lectura",""]
    if t=="MENU":l += ["Menú de consultas","Elige una opción. También puedes escribir /consulta AYUDA."]
    elif t=="AYUDA":l += ["Comandos disponibles:",AYUDA]
    elif t in ("SALDOS","SALDO"):
        l += ["Saldos al "+r["hasta"],"Corte: "+str(r["corte"])]
        l += [f"{_limpio(a['nombre'])} ({a['id']}): {_cop(a['saldo_centavos'])}" for a in r["cuentas"]]
        if t=="SALDOS":l += ["Activos: "+_cop(r["activos_centavos"]),"Pasivos: "+_cop(r["pasivos_centavos"]),"Patrimonio: "+_cop(r["patrimonio_centavos"])]
        l += ["Estado: "+r["estado"],"Saldos registrados; no certifican completitud."]
    elif t=="OBLIGACIONES":
        l += ["Obligaciones al "+q["hasta"],"Estado: "+r["estado"]]
        for o in r["obligaciones"]:l.append(f"{o['id']} | {o['clase']} | {_cop(o['saldo_centavos'])}")
        for d in r["diferencias"] or []:l.append(f"{d['cuenta_id']} sin desglose: {_cop(d['saldo_sin_desglose_centavos'])}")
        if not r["obligaciones"]:l.append("Sin obligaciones detalladas observadas en el alcance.")
    elif t=="MOVIMIENTOS":
        l += ["Movimientos operativos hasta "+r["hasta"],"Estado: "+r["estado"]]
        for m in r["movimientos"]:
            l.append(f"{m['fecha']} | {m['tipo']} | {_limpio(m['descripcion'])}")
            l.append("Referencia: "+m["referencia"])
            l.append("; ".join(f"{e['cuenta_id']}: {_cop(e['importe_centavos'])}" for e in m["efectos"] if e["clase"] in ("ACTIVO","PASIVO")))
        if not r["movimientos"]:l.append("Sin movimientos registrados en el alcance consultado.")
        if r["hay_mas"]:l.append("Hay más movimientos; acota el período.")
        l.append("No incluye apertura; efectos contables con signo.")
    else:
        l += [f"{r['desde']} a {r['hasta']}",f"Universo: {r['universo']}",f"Estado: {r['estado']}"]
        if t in ("RESUMEN","INGRESOS","HISTORICO"):l.append("Ingresos: "+_cop(r["ingresos_centavos"]))
        if t in ("RESUMEN","GASTOS","HISTORICO"):l.append("Gastos: "+_cop(r["gastos_centavos"]))
        if t=="RESUMEN":
            a,b=r["ingresos_centavos"],r["gastos_centavos"]
            l.append("Resultado neto: "+_cop(a-b if a is not None and b is not None else None))
        if t=="HISTORICO":l.append("Historia bruta incompleta; no sumar con el libro operativo.")
        else:l.append("Transferencias propias excluidas de ingresos/gastos. No certifica completitud.")
    l+=["","Consulta del libro registrado; puede faltar actividad aún no registrada."]
    s="\n".join(l)
    if len(s)>3500:raise ErrorCity("RESPUESTA_SUPERA_LIMITE_ACOTAR")
    return s

def ejecutar(ruta,d,*,hoy=None):
    hoy=hoy or PERFIL.fecha_economica
    q=interpretar(d,hoy)
    t=q["tipo"]
    with closing(conectar(ruta,lectura=True)) as c:
        c.execute("BEGIN");_verificar_base(c)
        if t in ("AYUDA","MENU"):r={"comandos":AYUDA}
        elif t in ("SALDOS","SALDO"):
            r=consultas.saldos(c,q["hasta"])
            if t=="SALDO":
                a=[x for x in r["cuentas"] if x["id"]==q["cuenta"]]
                if not a:raise ErrorCity("CUENTA_NO_ADMITIDA")
                r={"estado":r["estado"],"corte":r["corte"],"hasta":r["hasta"],"cuentas":a}
        elif t in ("RESUMEN","INGRESOS","GASTOS"):
            r=consultas.ingresos_gastos(c,q["desde"],q["hasta"])
            if t=="INGRESOS":r.pop("gastos_centavos",None)
            if t=="GASTOS":r.pop("ingresos_centavos",None)
            if t=="RESUMEN":
                a,b=r["ingresos_centavos"],r["gastos_centavos"]
                r["resultado_neto_centavos"]=a-b if a is not None and b is not None else None
        elif t=="HISTORICO":r=consultas.historial_bruto(c,q["desde"],q["hasta"])
        elif t=="OBLIGACIONES":r=consultas.obligaciones(c,q["hasta"])
        elif t=="MOVIMIENTOS":r=_movimientos(c,q)
        else:_err()
        return {"entorno":"ENSAYO_INTEGRACION","solo_lectura":True,"moneda":"COP","consulta":q,"resultado":r,"mensaje":_mensaje(q,r)}
