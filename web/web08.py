"""City Web v0.2.0 – UI de lectura. Solo conoce el cliente HTTP, no SQLite."""
import os
from datetime import date, timedelta
import streamlit as st
import plotly.graph_objects as go
from cliente08 import Cliente08, ErrorAPI
from contrato08 import HOST, INTEGRACION

PAGES=["Inicio","Cuentas","Ingresos y gastos","Movimientos","Tarjetas y obligaciones","Cobertura histórica"]
TIPOS=["INGRESO","GASTO","TRANSFERENCIA","COMPRA_CREDITO","PAGO_TARJETA","PRESTAMO_OTORGADO",
       "PRESTAMO_RECIBIDO","COBRO_PRINCIPAL","ABONO_PRINCIPAL","INTERES_PAGADO","INTERES_RECIBIDO",
       "CARGO_INTERES_COMISION","DEVOLUCION","AJUSTE","REVERSION","AHORRO_SEPARADO","COBRO_MIXTO","PAGO_MIXTO","CUOTAS"]
USOS=["ANALITICO_BRUTO","SOLO_DESCRIPTIVO","PENDIENTE","EXCLUIDO"]
NOMBRES_USO={"ANALITICO_BRUTO":"Agregable", "SOLO_DESCRIPTIVO":"Solo descriptivo",
             "PENDIENTE":"Pendiente de validación", "EXCLUIDO":"Excluido del análisis"}
ESTADOS={"SIN_APERTURA_AL_PERIODO":"Sin apertura para este periodo",
 "SIN_COBERTURA_OPERATIVA":"Periodo sin cobertura operativa","PARCIAL_POR_CORTE":"Cobertura parcial por fecha de corte",
 "REGISTRADO_OPERATIVO_NO_CERTIFICA_COMPLETITUD":"Actividad registrada; no certifica completitud",
 "SIN_OBSERVACIONES_AGREGABLES":"Sin observaciones agregables",
 "OBSERVACIONES":"Observaciones históricas; cobertura no certificada","OPERATIVO_DESDE_CORTE":"Saldos desde la apertura"}
AZUL="#3066A3";VERDE="#087F68";ROJO="#BA485E";GRIS="#8795A5";AMBAR="#B47819"

# Estilos visuales exclusivamente de presentación. Los importes siguen viniendo de la API.
ESTILO_METRICA={"Patrimonio registrado":"azul","Patrimonio":"azul","Activos":"verde",
    "Pasivos":"rosa","Resultado neto":"azul","Ingresos registrados":"verde",
    "Gastos registrados":"rosa","Registros agregables":"azul","Meses con registros":"verde",
    "Meses sin registros agregables":"ambar"}

def cop(v,signo=False):
    if v is None:return "No disponible"
    if type(v) is not int:raise ValueError("MONTO_NO_EXACTO")
    a,b=divmod(abs(v),100)
    return ("−" if v<0 else "+" if signo and v>0 else "")+"$"+f"{a:,}".replace(",",".")+f",{b:02d}"

def estado(r):
    return ESTADOS.get(r.get("estado"),(r.get("estado") or "").replace("_"," ").capitalize())

def figura():
    f=go.Figure()
    f.update_layout(template="plotly_white",height=315,margin=dict(l=12,r=18,t=15,b=10),
        font=dict(color="#33465B",size=12),legend=dict(orientation="h",y=1.10,x=0),
        bargap=0.26,hoverlabel=dict(bgcolor="#FFFFFF",font_color="#19324D"),
        paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)")
    f.update_yaxes(gridcolor="#DCE6F0",tickprefix="$",tickformat=",.0f")
    f.update_xaxes(showgrid=False)
    return f

def chart_ig(r):
    f=figura()
    for k,n,color in [("ingresos_centavos","Ingresos",VERDE),("gastos_centavos","Gastos",ROJO)]:
        filas=r["puntos"]
        f.add_bar(x=[x["hasta"] for x in filas],y=[x[k]/100 if x[k] is not None else None for x in filas],
                  name=n,marker_color=color,customdata=[cop(x[k]) for x in filas],
                  hovertemplate="%{x}<br>%{customdata}<extra>"+n+"</extra>")
    f.update_layout(barmode="group")
    return f

def chart_patrimonio(r):
    f=figura();p=r["puntos"]
    f.add_scatter(x=[x["hasta"] for x in p],y=[x["patrimonio_centavos"]/100 if x["patrimonio_centavos"] is not None else None for x in p],
        customdata=[cop(x["patrimonio_centavos"])+(" · Apertura" if x["apertura"] else "") for x in p],
        mode="lines+markers",line=dict(color=AZUL,width=3),marker=dict(size=7,color=AZUL),connectgaps=False,
        hovertemplate="%{x}<br>%{customdata}<extra>Patrimonio</extra>",name="Patrimonio")
    f.update_layout(showlegend=False);return f

def chart_cat(r):
    f=figura()
    for k,n,color in [("ingresos_centavos","Ingresos",VERDE),("gastos_centavos","Gastos",ROJO)]:
        filas=r["categorias"]
        f.add_bar(y=[x["nombre"] for x in filas],x=[x[k]/100 for x in filas],orientation="h",name=n,
                  marker_color=color,customdata=[cop(x[k]) for x in filas],
                  hovertemplate="%{y}<br>%{customdata}<extra>"+n+"</extra>")
    f.update_yaxes(tickprefix="",tickformat="",gridcolor="rgba(0,0,0,0)")
    f.update_xaxes(tickprefix="$",tickformat=",.0f",showgrid=True,gridcolor="#DCE6F0")
    f.update_layout(barmode="group",height=max(280,50*len(r["categorias"])+80))
    return f

def perfil():
    # Sin valores predeterminados: no reutilizar la configuración de otra instalación.
    if os.environ.get("CITY08_MODO")!="LOCAL_INTEGRACION":
        raise ValueError("MODO_WEB_INVALIDO")
    return INTEGRACION


def cliente():
    entorno=perfil()
    puerto=int(os.environ["CITY08_PUERTO_API"])
    token=os.environ["CITY08_TOKEN_INTEGRACION"]
    return Cliente08(puerto,token,host=HOST,entorno=entorno)


def fechas_periodo(historico=False):
    hoy=date.fromisoformat(st.session_state["fecha_web"])
    corte=date.fromisoformat(st.session_state["corte_web"])
    # El mes del corte es una elección de navegación, no una suposición de cobertura.
    if historico:return corte.replace(day=1),min(corte,hoy),hoy
    inicio=max(hoy.replace(day=1),corte+timedelta(days=1))
    return min(inicio,hoy),hoy,hoy


def q(cl,n,**p):
    obj=cl.consultar(n,**p)
    st.session_state["ultima_consulta"]=obj["consultado_utc"]
    return obj["resultado"]

def rango(prefijo,historico=False):
    a,b=st.columns(2)
    d,h,maximo=fechas_periodo(historico)
    desde=a.date_input("Desde",d,min_value=date(2000,1,1),max_value=maximo,key=prefijo+"_d")
    hasta=b.date_input("Hasta",h,min_value=date(2000,1,1),max_value=maximo,key=prefijo+"_h")
    if desde>hasta:
        st.warning("La fecha inicial no puede ser posterior a la final.");st.stop()
    if (hasta-desde).days>3652:
        st.warning("Selecciona un intervalo de hasta diez años.");st.stop()
    return {"desde":desde.isoformat(),"hasta":hasta.isoformat()}


def fecha_saldo(key):
    valor=maximo=date.fromisoformat(st.session_state["fecha_web"])
    return st.date_input("Saldos al",valor,min_value=date(2000,1,1),max_value=maximo,key=key).isoformat()

def metricas(pares,moneda=True):
    for i,(c,(nombre,v)) in enumerate(zip(st.columns(len(pares)),pares)):
        estilo=ESTILO_METRICA.get(nombre,"azul")
        with c:
            with st.container(border=True,key=f"metrica-{estilo}-{i}"):
                st.metric(nombre,cop(v) if moneda else v)

def tabla(filas,vacio="Sin registros para los filtros seleccionados."):
    if filas:st.dataframe(filas,hide_index=True,width="stretch")
    else:st.info(vacio)

def paginar(cl,n,p,key):
    firma=repr(sorted(p.items()))
    k=key+"_paginacion"
    if k not in st.session_state or st.session_state[k]["firma"]!=firma:
        st.session_state[k]={"firma":firma,"cursores":[None]}
    curs=st.session_state[k]["cursores"]
    try:r=q(cl,n,**p,cursor=curs[-1])
    except ErrorAPI as e:
        if e.status in (400,409) and len(curs)>1:
            st.session_state[k]={"firma":firma,"cursores":[None]}
            st.warning("La página dejó de ser válida. Se reinició la navegación.")
            r=q(cl,n,**p,cursor=None);curs=st.session_state[k]["cursores"]
        else:raise
    a,b,c=st.columns([1,2,1])
    if a.button("Anterior",disabled=len(curs)==1,key=key+"_prev",width="stretch"):
        curs.pop();st.rerun()
    b.caption(f'{r["desde_fila"]}–{r["hasta_fila"]} de {r["total"]} registros · Página {len(curs)}')
    if c.button("Siguiente",disabled=not r["cursor_siguiente"],key=key+"_next",width="stretch"):
        curs.append(r["cursor_siguiente"]);st.rerun()
    return r

def movimientos(cl,p,key,limite=25):
    return paginar(cl,"MOVIMIENTOS",dict(p,limite=limite),key)

def mostrar_movimientos(r,key,detalle=True):
    filas=r["filas"]
    tabla([{"Fecha":f["fecha"],"Tipo":f["tipo"].replace("_"," ").title(),"Descripción":f["descripcion"],
        "Ingreso":cop(f["ingresos_centavos"]),"Gasto":cop(f["gastos_centavos"]),
        "Variaciones de saldo":" · ".join(e["cuenta"]+": "+cop(e["variacion_saldo_centavos"],True)
                        for e in f["efectos"] if e["variacion_saldo_centavos"] is not None)}
         for f in filas])
    if detalle and filas:
        f=st.selectbox("Ver detalle de movimiento",filas,format_func=lambda f:f'{f["fecha"]} · {f["descripcion"]} · {f["id"][:10]}',key=key+"_detalle")
        with st.expander("Detalle contable y trazabilidad"):
            st.text("Referencia: "+f["id"])
            for k,n in [("relacionado_id","Relacionado"),("revierte_id","Revierte"),("reemplaza_id","Reemplaza")]:
                if f[k]:st.text(n+": "+f[k])
            tabla([{"Cuenta":e["cuenta"],"Clase":e["clase"],"Categoría":e["categoria"] or "—",
                    "Efecto (débito + / crédito −)":cop(e["importe_centavos"],True),
                    "Variación saldo":cop(e["variacion_saldo_centavos"],True)} for e in f["efectos"]])

def inicio(cl):
    st.title("Resumen financiero")
    st.caption("Patrimonio y actividad registrados, no una certificación de tu situación total.")
    p=rango("inicio");fs=fecha_saldo("inicio_saldo")
    d=q(cl,"DASHBOARD",**p,fecha_saldo=fs);s,r=d["saldos"],d["resumen"]
    metricas([("Patrimonio registrado",s["patrimonio_centavos"]),("Activos",s["activos_centavos"]),
        ("Pasivos",s["pasivos_centavos"]),("Resultado neto",r["resultado_neto_centavos"])])
    st.caption(f"Saldos al {fs} · I/G del {p['desde']} al {p['hasta']} · {estado(r)}")
    a,b=st.columns(2)
    with a:
        st.subheader("Ingresos y gastos")
        granular="DIA" if (date.fromisoformat(p["hasta"])-date.fromisoformat(p["desde"])).days<62 else "MES"
        st.plotly_chart(chart_ig(q(cl,"SERIES_IG",**p,granularidad=granular,universo="OPERATIVO")),key="inicio_ig",width="stretch",theme=None)
    with b:
        st.subheader("Evolución del patrimonio")
        st.plotly_chart(chart_patrimonio(q(cl,"SERIES_PATRIMONIO",**p,granularidad=granular)),key="inicio_p",width="stretch",theme=None)
    st.caption("Los gráficos consultan instantáneas individuales. Los cuatro indicadores superiores comparten una transacción.")
    st.subheader("Últimos movimientos del periodo")
    r=q(cl,"MOVIMIENTOS",**p,limite=5)
    mostrar_movimientos(r,"inicio",False)

def cuentas(cl):
    st.title("Cuentas")
    s=q(cl,"SALDOS",hasta=fecha_saldo("cuentas_saldo"))
    metricas([("Activos",s["activos_centavos"]),("Pasivos",s["pasivos_centavos"]),("Patrimonio",s["patrimonio_centavos"])])
    st.caption(estado(s))
    clase=st.selectbox("Mostrar",["Todas","ACTIVO","PASIVO"],key="cuentas_clase")
    tipos=sorted({x["tipo"] for x in s["cuentas"] if clase=="Todas" or x["clase"]==clase})
    tipo=st.selectbox("Tipo de cuenta",["Todos"]+tipos,key="cuentas_tipo")
    fs=[x for x in s["cuentas"] if (clase=="Todas" or x["clase"]==clase) and (tipo=="Todos" or x["tipo"]==tipo)]
    tabla([{"Cuenta":x["nombre"],"Clase":x["clase"],"Tipo":x["tipo"],"Saldo":cop(x["saldo_centavos"])} for x in fs])
    if fs:
        sel=st.selectbox("Consultar movimientos de una cuenta",fs,format_func=lambda x:x["nombre"],key="cuentas_detalle")
        p=rango("cuenta_mov")
        mostrar_movimientos(movimientos(cl,dict(p,cuenta_id=sel["id"]),"cuentapage"),"cuentamov")

def analisis(cl):
    st.title("Ingresos y gastos")
    u=st.radio("Universo de datos",["Operativo","Histórico bruto"],horizontal=True,key="universo_ig")
    hist=u=="Histórico bruto"
    p=rango("ig_hist" if hist else "ig_op",hist)
    granular=st.selectbox("Agrupar por",["MES","DIA"],format_func=lambda x:"Mes" if x=="MES" else "Día")
    if granular=="DIA" and (date.fromisoformat(p["hasta"])-date.fromisoformat(p["desde"])).days>=366:
        st.warning("Para intervalos largos selecciona Mes.");st.stop()
    r=q(cl,"SERIES_IG",**p,granularidad=granular,universo="HISTORICO" if hist else "OPERATIVO")
    total=r["total"]
    pares=[("Ingresos registrados",total["ingresos_centavos"]),("Gastos registrados",total["gastos_centavos"])]
    if not hist:
        # El neto viene de la consulta canónica, no de los puntos gráficos.
        neto=total["resultado_neto_centavos"]
        pares.append(("Resultado neto",neto))
    metricas(pares);st.caption(estado(total))
    if hist:st.warning("Histórico bruto incompleto. No sumar al libro operativo ni al patrimonio.")
    st.plotly_chart(chart_ig(r),width="stretch",key="analisis_ig",theme=None)
    tabla([{"Desde":x["desde"],"Hasta":x["hasta"],"Ingresos":cop(x["ingresos_centavos"]),
        "Gastos":cop(x["gastos_centavos"]),"Estado":estado(x)} for x in r["puntos"]])
    if not hist:
        st.subheader("Por categoría de los efectos")
        st.caption("Desglose consultado en una instantánea independiente de la serie.")
        c=q(cl,"CATEGORIAS_IG",**p)
        if c["categorias"]:st.plotly_chart(chart_cat(c),width="stretch",key="analisis_cat",theme=None)
        tabla([{"Categoría":x["nombre"],"Ingresos":cop(x["ingresos_centavos"]),"Gastos":cop(x["gastos_centavos"])} for x in c["categorias"]])
    else:st.caption("No se infieren categorías históricas faltantes.")

def historial_tabla(cl,p,key,uso_inicial="Todos"):
    a,b,c=st.columns(3)
    uso=a.selectbox("Registros",["Todos"]+USOS,index=(["Todos"]+USOS).index(uso_inicial),
        format_func=lambda u:NOMBRES_USO.get(u,u),key=key+"_uso")
    tip=b.selectbox("Tipo",["Todos"]+["INGRESO","GASTO","CARGO_INTERES_COMISION","AJUSTE","ABONO_PRINCIPAL","COBRO_PRINCIPAL","DEVOLUCION","INTERES_PAGADO","PAGO_TARJETA","PRESTAMO_OTORGADO","PRESTAMO_RECIBIDO","TRANSFERENCIA"],key=key+"_tipo")
    lim=c.selectbox("Filas por página",[10,25,50,100],index=1,key=key+"_lim")
    p=dict(p,limite=lim)
    if uso!="Todos":p["uso"]=uso
    if tip!="Todos":p["tipo"]=tip
    r=paginar(cl,"HISTORIAL_FILAS",p,key)
    tabla([{"Fecha observada":x["fecha_observada"],"Descripción":x["descripcion"] or "—","Tipo":x["tipo_confirmado"] or "No confirmado",
        "Importe observado":cop(x["importe_centavos"]),"Uso":NOMBRES_USO[x["uso_analitico"]],
        "Origen":f'{x["procedencia"]["archivo"]} / {x["procedencia"]["hoja"]} / {x["procedencia"]["celda"]}'} for x in r["filas"]])
    st.caption("Solo fechas observadas. Los importes de filas no agregables son evidencia, no totales financieros.")

def explorador(cl):
    st.title("Movimientos")
    u=st.radio("Universo",["Operativo","Histórico bruto"],horizontal=True,key="mov_universo")
    p=rango("mov_hist" if u=="Histórico bruto" else "mov_op",u=="Histórico bruto")
    if u=="Histórico bruto":
        historial_tabla(cl,p,"hist_mov");return
    cat=q(cl,"CATALOGOS");a,b,c=st.columns(3)
    tipo=a.selectbox("Tipo",["Todos"]+TIPOS,key="mov_tipo")
    cuenta=b.selectbox("Cuenta",[None]+cat["cuentas"],format_func=lambda x:x["nombre"] if x else "Todas",key="mov_cuenta")
    categoria=c.selectbox("Categoría",[None,{"id":None,"nombre":"Sin clasificar"}]+cat["categorias"],format_func=lambda x:x["nombre"] if x else "Todas",key="mov_cat")
    texto=st.text_input("Buscar descripción",max_chars=100,key="mov_texto")
    lim=st.selectbox("Filas por página",[10,25,50,100],index=1,key="mov_lim")
    if tipo!="Todos":p["tipo"]=tipo
    if cuenta:p["cuenta_id"]=cuenta["id"]
    if categoria:
        if categoria["id"] is None:p["sin_categoria"]=True
        else:p["categoria_id"]=categoria["id"]
    if texto:p["texto"]=texto
    r=movimientos(cl,p,"mov",lim)
    st.caption(estado(r)+". La apertura se muestra en patrimonio, no aquí.")
    mostrar_movimientos(r,"mov")

def obligaciones(cl):
    st.title("Tarjetas y obligaciones")
    fs=fecha_saldo("obl_fecha");r=q(cl,"OBLIGACIONES",hasta=fs);s=r["saldos"]
    st.caption("Saldo de control y desglose; no se suman nuevamente las obligaciones.")
    cuentas=[x for x in s["cuentas"] if x["tipo"] in ("TARJETA","DEUDAS_POR_PAGAR","PRESTAMOS_POR_COBRAR")]
    for x in cuentas:
        with st.container(border=True):
            a,b=st.columns([2,1]);a.subheader(x["nombre"]);b.metric("Saldo registrado",cop(x["saldo_centavos"]))
            dif=next((d for d in (r["diferencias"] or []) if d["cuenta_id"]==x["id"]),None)
            if dif:st.caption("Saldo sin desglose: "+cop(dif["saldo_sin_desglose_centavos"]))
            obs=[o for o in r["obligaciones"] if o["cuenta_id"]==x["id"]]
            tabla([{"Obligación":o["descripcion"],"Clase":o["clase"],"Saldo":cop(o["saldo_centavos"]),"Estado":o["estado_saldo"]} for o in obs],"Sin detalle registrado.")
            for o in obs:
                if o["calendario"]:
                    with st.expander("Calendario pactado · "+o["descripcion"]):
                        tabla([{"Cuota":c["numero"],"Vencimiento":c["vencimiento"],"Principal":cop(c["principal_centavos"]),
                             "Interés pactado":cop(c["interes_centavos"])} for c in o["calendario"]])
                        st.caption("Calendario documentado. No indica qué cuota ha sido pagada.")

def chart_cobertura(meses):
    """Conteos de registros, no montos ni porcentaje de completitud."""
    f=figura()
    etiquetas=[m["desde"][:7] for m in meses]
    conteos=[m["usos"]["ANALITICO_BRUTO"] for m in meses]
    rangos=[m["desde"]+" al "+m["hasta"] for m in meses]
    f.add_bar(x=etiquetas,y=conteos,customdata=rangos,name="Registros agregables",
        marker_color=AZUL,hovertemplate="%{customdata}<br>%{y} registros agregables<extra></extra>")
    huecos=[i for i,n in enumerate(conteos) if n==0]
    if huecos:
        f.add_scatter(x=[etiquetas[i] for i in huecos],y=[0]*len(huecos),
            customdata=[rangos[i] for i in huecos],mode="markers",name="Sin registros agregables",
            marker=dict(color=AMBAR,symbol="diamond-open",size=11,line=dict(width=2)),
            hovertemplate="%{customdata}<br>Sin registros agregables<extra></extra>")
    f.update_yaxes(tickprefix="",tickformat="d",rangemode="tozero")
    f.update_xaxes(type="category",title_text="Mes")
    f.update_layout(height=300)
    return f


def cobertura(cl):
    st.title("Cobertura histórica")
    st.caption("Identifica los periodos que tienen registros aptos para analizar ingresos y gastos históricos.")
    p=rango("cobertura",True)
    r=q(cl,"COBERTURA",**p)
    meses=r["meses"]
    con_registros=sum(m["estado"]=="OBSERVACIONES_AGREGABLES" for m in meses)
    metricas([("Registros agregables",r["usos_periodo_observado"]["ANALITICO_BRUTO"]),
              ("Meses con registros",con_registros),
              ("Meses sin registros agregables",len(meses)-con_registros)],moneda=False)
    st.caption("Solo el intervalo seleccionado; el primer y último mes pueden ser parciales.")
    st.warning("Un mes sin registros agregables no significa cero ingresos o gastos. Tener registros tampoco certifica que el mes esté completo.")
    st.caption("Corte inclusivo del libro operativo: "+str(r["corte"])+". El histórico no se suma a ese libro ni al patrimonio.")
    if r["corte"] and p["hasta"]>r["corte"]:
        st.info("El intervalo alcanza fechas del periodo operativo. Aquí solo se muestran registros históricos; consulta los movimientos operativos por separado.")
    st.subheader("Actividad histórica registrada")
    st.plotly_chart(chart_cobertura(meses),width="stretch",key="cobertura_chart",theme=None)
    tabla([{"Desde":m["desde"],"Hasta":m["hasta"],"Registros agregables":m["usos"]["ANALITICO_BRUTO"],
            "Cobertura":"Con registros" if m["usos"]["ANALITICO_BRUTO"] else "Sin registros agregables"}
           for m in meses])
    st.subheader("Explorar registros históricos")
    historial_tabla(cl,p,"cob_hist",uso_inicial="ANALITICO_BRUTO")
    with st.expander("Calidad y trazabilidad del histórico"):
        st.caption("Auditoría del histórico completo, no solo del intervalo seleccionado. No son deudas, pagos pendientes ni mensajes de Telegram.")
        st.markdown("""- **Agregable:** contribuye al análisis bruto histórico.
- **Solo descriptivo:** evidencia conservada sin contribuir a los totales.
- **Pendiente de validación:** evidencia que no pudo clasificarse con certeza; no se contabiliza.
- **Excluido del análisis:** evidencia deliberadamente apartada del análisis, no eliminada.""")
        tabla([{"Uso":NOMBRES_USO[u],"Total histórico":r["usos_globales"][u],
                "En intervalo (fecha observada)":r["usos_periodo_observado"][u],
                "Sin fecha observada (global)":r["sin_fecha_observada_global"][u],
                "Con fecha estimada (global)":r["con_fecha_estimada_global"][u]} for u in USOS])
        st.caption("Las fechas estimadas forman parte de las filas sin fecha observada; no se suman como una categoría adicional.")
        tabla([{"Desde":m["desde"],"Hasta":m["hasta"],**{NOMBRES_USO[u]:m["usos"][u] for u in USOS}}
               for m in meses])

def main():
    st.set_page_config(page_title="City | Finanzas personales",page_icon="🏙️",layout="wide",initial_sidebar_state="expanded")
    st.markdown("""<style>
    .block-container {padding-top:2.1rem;padding-bottom:2.5rem}
    [data-testid="stMain"] h1 {letter-spacing:-0.035em;color:#19324D}
    [data-testid="stMain"] h2, [data-testid="stMain"] h3 {color:#233E5A;letter-spacing:-0.02em}
    [data-testid="stSidebar"] h1 {letter-spacing:-0.065em;font-weight:800;color:#FFFFFF}
    [data-testid="stSidebar"] [data-testid="stRadio"] label {padding:0.34rem 0.25rem}
    [data-testid="stMetricValue"] {font-size:clamp(1.1rem,1.65vw,1.65rem);font-variant-numeric:tabular-nums}
    [data-testid="stMetricLabel"] {font-size:0.85rem}
    [class*="st-key-metrica-"] {border-radius:0.85rem}
    [class*="st-key-metrica-azul-"] {background:#E9F2FC;border-top:3px solid #3066A3}
    [class*="st-key-metrica-verde-"] {background:#E5F5EF;border-top:3px solid #087F68}
    [class*="st-key-metrica-rosa-"] {background:#FCECF0;border-top:3px solid #BA485E}
    [class*="st-key-metrica-ambar-"] {background:#FFF3DB;border-top:3px solid #B47819}
    [data-testid="stDataFrame"] {border-radius:0.6rem}
    </style>""",unsafe_allow_html=True)
    with st.sidebar:
        st.title("City")
        st.caption("Finanzas personales")
        try: modo_visual=perfil()
        except ValueError:modo_visual=None
        aviso={INTEGRACION:"ENSAYO INTEGRACIÓN · SOLO LECTURA"}.get(modo_visual,"ENTORNO NO CONFIGURADO")
        st.info(aviso)
        pagina=st.radio("Navegación",PAGES,key="pagina",label_visibility="collapsed")
        st.divider()
        if st.button("Actualizar consultas",width="stretch"):
            for k in list(st.session_state):
                if k.endswith("_paginacion"):del st.session_state[k]
        st.caption("v0.2.0 · COP · Fecha económica Bogotá")
    try:
        cl=cliente();salud=cl.salud()
        corte=date.fromisoformat(salud["corte"])
        hoy=date.fromisoformat(salud["fecha_economica"])
        if corte>=hoy or corte<date(2000,1,1):raise ValueError("FECHA_WEB_INVALIDA")
        st.session_state["corte_web"]=corte.isoformat()
        st.session_state["fecha_web"]=hoy.isoformat()
        {PAGES[0]:inicio,PAGES[1]:cuentas,PAGES[2]:analisis,PAGES[3]:explorador,PAGES[4]:obligaciones,PAGES[5]:cobertura}[pagina](cl)
        st.caption("Última consulta UTC: "+st.session_state.get("ultima_consulta","—"))
    except ErrorAPI as e:
        st.error("Consulta no disponible. Verifica la API y los filtros. ("+str(e.status)+": "+e.codigo+")")
    except (ValueError,OSError,KeyError,TypeError):
        st.error("La configuración local no está disponible. Inicia City con el procedimiento del entorno autorizado.")
    except Exception:
        st.error("No se pudo mostrar esta pantalla. Revisa el entorno local; no se han modificado datos.")

if __name__=="__main__":main()
