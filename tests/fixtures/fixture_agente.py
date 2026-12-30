"""Fixture sintética de regresión del agente, sin archivos existentes."""
from pathlib import Path
from contextlib import closing
from city04.db import conectar,migrar,verificar,transaccion,canon
from city04 import servicio
from entorno_prod import CATALOGO,verificar_base,PERFIL,MARCA_HISTORIAL,MARCA_APERTURA

BOT,CHAT="123456789","123456788"

def fixture(ruta):
    # Archivo nuevo exclusivamente, nunca reutilizar una base existente.
    ruta=Path(ruta)
    with ruta.open("xb"):pass
    try:
        with closing(conectar(ruta)) as c:
            migrar(c)
            servicio.configurar(c,"fixture:catalogo",cuentas=[{"id":k,"nombre":k,"clase":v[0],"tipo":v[1]} for k,v in CATALOGO.items()])
            servicio.abrir(c,MARCA_APERTURA,fecha_corte=PERFIL.corte,evidencia="Fixture sintetica",confirmado=True,
                verificaciones=[{"cuenta_id":k,"saldo_centavos":1000000 if k in ("demo_efectivo","demo_banco_a","demo_billetera_a") else 0,"fecha_observacion":PERFIL.corte+"T23:59:59-05:00","referencia_evidencia":"Fixture"} for k in CATALOGO],
                origen={"fuente":"MANUAL","referencia":MARCA_APERTURA,"contenido":{"sintetico":True}})
            with transaccion(c):
                c.execute("INSERT INTO lotes_historial VALUES(?,?,?,?,?)",(MARCA_HISTORIAL,"1.0",PERFIL.inicio,canon({"sintetico":True,"perfil":PERFIL.huella}),PERFIL.huella))
                i=0
                for uso,n in PERFIL.historico.items():
                    est="ACEPTADO" if uso in ("ANALITICO_BRUTO","SOLO_DESCRIPTIVO") else uso
                    tp="INGRESO" if uso=="ANALITICO_BRUTO" else "TRANSFERENCIA" if uso=="SOLO_DESCRIPTIVO" else None
                    for _ in range(n):
                        i+=1
                        ref="demo-h-"+str(i)
                        c.execute("INSERT INTO registros_origen VALUES(?,?,?,?,?,?,?,?,?)",(ref,MARCA_HISTORIAL,"EXCEL",canon(["DEMO.xlsx","DEMO",f"A{i}"]),PERFIL.huella,canon({"sintetico":True,"fila":i}),PERFIL.inicio,est,"fixture"))
                        c.execute("INSERT INTO historial_analitico(id,registro_origen_id,tipo_confirmado,importe_centavos,moneda,fecha_observada,estado_validacion,motivo,id_hecho_estable) VALUES(?,?,?,?,?,?,?,?,?)",(ref,ref,tp,100 if tp else None,"COP",PERFIL.corte if tp else None,est,"fixture",ref if tp else None))
                        c.execute("INSERT INTO uso_analitico VALUES(?,?,0,?)",(ref,uso,int(uso=="ANALITICO_BRUTO")))
                        if est=="PENDIENTE":c.execute("INSERT INTO evidencia_documental VALUES(?,?,?,?,?,?)",(ref,"fixture","ACEPTADA_CON_LIMITACION",None,"fixture",canon({"sintetico":True})))
            verificar_base(c);verificar(c)
    except BaseException:
        ruta.unlink(missing_ok=True)
        raise

