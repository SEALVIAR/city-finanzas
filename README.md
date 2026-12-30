# City — finanzas personales

Monorepositorio en construcción. Primera versión integrada prevista: v0.1.0 (todavía no publicada ni etiquetada).

## Estado: checkpoint 08R.4 (candidata)

Contiene el núcleo City04 y sus tres migraciones sin modificaciones, los adaptadores del agente, el perfil DEMO, el contrato HTTP de City Web y su interfaz Streamlit v0.2.0 adaptada al ensayo. Es una candidata de ensayo reproducible, no una versión de producción. Incluye el workflow n8n desactivado y Apps Script bloqueado para despliegue, con pruebas offline. Incluye un arranque Docker Compose exclusivamente sintético.

## Arranque de demostración (08R.3)

Requiere Docker Desktop iniciado con Docker Compose v2. En una carpeta nueva, desde la raíz:

    docker compose -p city08r-demo up -d --build --wait
    docker compose -p city08r-demo exec -T demo /opt/city-venv/bin/python -B scripts/verificar_demo_http.py

Abra http://127.0.0.1:18501 y verifique 4 indicadores en Inicio; el patrimonio ficticio debe ser $30.980,81. El verificador debe emitir CITY_DEMO_HTTP_VERIFICADO. Para apagar exclusivamente esta demostración:

    docker compose -p city08r-demo down

Sin archivos, tokens, cuentas ni variables reales, sin montar carpetas del equipo, y sin iniciar n8n, Telegram, Apps Script u Ollama. El libro se genera en memoria temporal del contenedor (tmpfs); se descarta al detenerlo. Consulte [la arquitectura de demo y sus límites](docs/compose_demo.md).

## Verificar

Python 3.12 (referencia verificada) con SQLite >= 3.37. Ejecute desde la raíz del árbol extraído. El verificador del backend sólo requiere la biblioteca estándar (con soporte de la zona America/Bogota):

```
python -B scripts/verificar_backend.py
```

Para agregar las pruebas reales de la UI use un entorno virtual nuevo. En PowerShell, sin activar ese entorno:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r web/requirements.lock.txt
.\.venv\Scripts\python.exe -B scripts/verificar_web.py
```

En Linux, las dos últimas órdenes usan `.venv/bin/python`. Las versiones principales están en web/requirements.txt; el archivo lock fija las 44 dependencias de referencia. La instalación descarga paquetes, no datos de City. La regresión usa exclusivamente archivos temporales, HTTP en loopback y AppTest. No requiere arrancar Docker ni introducir tokens. La instalación real en Windows debe verificarse independientemente de Linux.

Se esperan DEPENDENCIAS_WEB_OK: 44/44, FRONTERA_UI_OK, HUELLAS_NUCLEO_OK: 8/8, 16 pruebas del núcleo, 52 de backend y 18 de interfaz, todas OK, y CITY_WEB_08R_2_3_VERIFICADO. No pasar rutas de bases existentes ni usar -O.

## Verificar automatizaciones (08R.2.4)

Las pruebas JavaScript requieren Node 24.24.0 sin paquetes npm. Con Node local, desde un entorno Python con las dependencias Web:

```
python -B scripts/verificar_automatizaciones.py --node-local
```

Si no tiene Node instalado: con Docker Desktop y la imagen pública `node:24.24.0-bookworm-slim` descargada previamente, utilice `--docker` en lugar de `--node-local`. Sólo se ejecuta un contenedor de Node efímero sin red y con siete archivos de código en un montaje temporal RO; no se inicia producción, n8n ni servicios financieros. No es una instalación Docker de City. Véase [automatizaciones](docs/automatizaciones.md). El modo Docker se debe verificar localmente.

El verificador incluye las 86 pruebas del bloque Web corregido y las 60 pruebas JS/contrato (146 en total); debe emitir CITY_AUTOMATIZACION_08R_2_4_VERIFICADO.

## Seguridad

Trabajar en carpeta nueva, nunca copiar encima de una instalación. No añadir bases, respaldos, configuración efectiva, tokens ni documentos privados. Sólo perfil sintético; IA sin red real. Las pruebas aíslan las variables y las preferencias Streamlit. No iniciar servicios para uso personal con este checkpoint; el arranque Compose sólo admite la demostración ficticia.

.gitignore es una defensa adicional, no una garantía. Revisar lista permitida y contenido antes de cualquier commit. No publicar ni crear tags todavía. El código propio no tiene licencia abierta otorgada (véase LICENSE). Antes de Git ejecutar python -B scripts/verificar_seguridad.py. La auditoría de dependencias deja un aviso residual sin parche; ver [seguridad](docs/seguridad.md) y [licencias](docs/licencias.md).

Véanse [automatizaciones](docs/automatizaciones.md), [perfil y fronteras de demo](docs/perfil_demo.md), [interfaz Web](docs/web_demo.md) y [versiones](docs/versions.md).
