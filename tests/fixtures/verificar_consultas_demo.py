"""Verificador de consultas extraído para regresión exclusivamente sintética."""
from datetime import date,timedelta
def verificar_consultas(cl):
    salud=cl.salud();h=date.fromisoformat(salud["fecha_economica"]);c=date.fromisoformat(salud["corte"])
    assert salud["solo_lectura"] and c<=h
    q=lambda n,**a:cl.consultar(n,**a)["resultado"]
    inicio=min(h,max(h.replace(day=1),c+timedelta(days=1)))
    p={"desde":inicio.isoformat(),"hasta":h.isoformat()}
    hist={"desde":c.replace(day=1).isoformat(),"hasta":c.isoformat()}
    sal=q("SALDOS",hasta=h.isoformat())
    d=q("DASHBOARD",**p,fecha_saldo=h.isoformat())
    assert sal==d["saldos"]  # comparar sólo durante pausa aprobada, si hay escritura concurrente repetir.
    total=q("RESUMEN",**p);assert total==d["resumen"]
    if sal["patrimonio_centavos"] is not None:
        assert sal["activos_centavos"]-sal["pasivos_centavos"]==sal["patrimonio_centavos"]
    obl=q("OBLIGACIONES",hasta=h.isoformat());assert obl["saldos"]==sal
    cat=q("CATALOGOS"); assert type(cat["cuentas"]) is list
    m=q("MOVIMIENTOS",**p,limite=25)
    assert len(m["filas"])<=25 and not any(f["tipo"]=="APERTURA" for f in m["filas"])
    if m["cursor_siguiente"]:
        otros=q("MOVIMIENTOS",**p,limite=25,cursor=m["cursor_siguiente"])
        assert not ({f["id"] for f in m["filas"]}&{f["id"] for f in otros["filas"]})
    bruto=q("HISTORICO",**hist);assert bruto["completitud_certificada"] is False
    filas=q("HISTORIAL_FILAS",**hist,limite=25);assert len(filas["filas"])<=25
    cobertura=q("COBERTURA",**hist);assert cobertura["completitud_certificada"] is False
    serie=q("SERIES_IG",**p,granularidad="DIA",universo="OPERATIVO")
    assert serie["total"]==total
    patrimonio=q("SERIES_PATRIMONIO",**p,granularidad="MES")
    assert patrimonio["puntos"][-1]["patrimonio_centavos"]==sal["patrimonio_centavos"]
    grupos=q("CATEGORIAS_IG",**p);assert grupos["total"]==total or all(
        grupos["total"].get(k)==total[k] for k in ("ingresos_centavos","gastos_centavos","n"))

