# City — Finanzas personales

[English overview](README.en.md) · [Ejecuciones CI](https://github.com/SEALVIAR/city-finanzas/actions/workflows/ci.yml) · [Licencia MIT](LICENSE)

City es un proyecto de portafolio que integra un motor financiero en Python, persistencia SQLite, una API HTTP de integridad controlada, un dashboard Streamlit y automatizaciones de referencia. Su objetivo es mostrar cómo construir un sistema personal mantenible, trazable y reproducible, manteniendo separados los datos, las reglas financieras y la inteligencia artificial.

**Versión de referencia:** v0.1.0 · **Demostración local con datos sintéticos, de solo lectura.**

Este repositorio contiene únicamente código saneado, documentación y pruebas. No incluye datos financieros personales, credenciales, bases reales, respaldos ni la configuración de una instalación privada. No es un instalador de producción.

## Probar City

Desde una carpeta independiente de cualquier instalación personal:

```sh
git clone https://github.com/SEALVIAR/city-finanzas.git
cd city-finanzas
docker compose -p city08r-demo up -d --build --wait
```

Abra [http://127.0.0.1:18501](http://127.0.0.1:18501). Consulte [la verificación completa y el apagado](#ejecutar-la-demostración).

## Qué demuestra

- **Integridad financiera:** importes en centavos enteros, movimientos y saldos reconciliables, migraciones SQLite y trazabilidad.
- **Backend:** API con separación entre lectura y escritura, validación de perfil, idempotencia, y bloqueo de escritura en la demostración.
- **Interfaz:** seis vistas de City Web para explorar cuentas, movimientos, cobertura, ingresos, gastos y obligaciones.
- **Automatización:** plantillas saneadas de n8n y Google Apps Script, con lógica de integración y pruebas offline; están deshabilitadas para servicios reales.
- **Reproducibilidad:** Docker Compose, fixture sintética regenerable y 44 dependencias Python con versiones fijadas.

## Arquitectura

```text
              Navegador (127.0.0.1:18501)
                         |
                  Streamlit + Plotly
                         |
                API HTTP de solo lectura
                         |
             Núcleo financiero + SQLite
                  fixture sintética
```

El contenedor de demostración aloja Streamlit y el backend; el puerto del backend permanece en loopback y la base temporal se elimina al detener el contenedor. Los contratos de automatización se conservan aparte y no se despliegan. Véanse [arquitectura de demo](docs/compose_demo.md) y [automatizaciones](docs/automatizaciones.md).

## Ejecutar la demostración

Requisitos: Docker Desktop/Engine con Docker Compose v2, conexión inicial para descargar la imagen base y dependencias. Desde la raíz del repositorio clonado:

```sh
docker compose -p city08r-demo up -d --build --wait
docker compose -p city08r-demo exec -T demo /opt/city-venv/bin/python -B scripts/verificar_demo_http.py
```

Abra [http://127.0.0.1:18501](http://127.0.0.1:18501). El patrimonio ficticio esperado es **COP 30.980,81**, con 35 movimientos y 9 cuentas sintéticas. La prueba debe emitir CITY_DEMO_HTTP_VERIFICADO.

Para apagar exclusivamente el ensayo:

```sh
docker compose -p city08r-demo down
```

No se necesitan cuentas de Telegram, Google, n8n ni Ollama. No utilizar datos reales ni publicar el puerto en una red. La imagen base está fijada por etiqueta y las ruedas por versiones, no por hashes de distribución.

## Pruebas

La [integración continua](https://github.com/SEALVIAR/city-finanzas/actions/workflows/ci.yml) define dos trabajos: regresiones sintéticas (Python y Node) con control del árbol permitido, y construcción del entorno Docker con verificación HTTP/WebSocket. Consulte las ejecuciones reales para conocer el resultado; la presencia del workflow no demuestra que las pruebas hayan pasado.

| Prueba | Alcance |
|---|---|
| Núcleo y migraciones | 16 regresiones y 8 huellas de referencia |
| Backend y API | 52 regresiones sobre fixtures nuevas |
| City Web | 18 pruebas AppTest |
| Automatizaciones | 60 pruebas JS/contrato offline |
| Demostración | HTTP, WebSocket real, métricas, bloqueo de escritura y huella de SQLite |

Las 146 regresiones se verificaron en la etapa de consolidación. Tras actualizar las dependencias de Web, las 86 pruebas Python/UI y el verificador de demo volvieron a pasar en Linux; la nueva demo también se verificó en Docker Desktop. No se repitieron las 60 pruebas JS porque las automatizaciones y sus pruebas conservan los mismos bytes. No se probaron integraciones productivas ni servicios reales.

Para ejecutar las pruebas web con Python 3.12 y SQLite >= 3.37, use un entorno virtual separado del árbol del repositorio y ejecute:

```sh
python -m pip install --only-binary=:all: -r web/requirements.lock.txt
python -B scripts/verificar_web.py
```

En el ejemplo, python es el ejecutable del entorno virtual activo. Para automatizaciones, use Node 24.24.0 con el mismo entorno Python y ejecute:

```sh
python -B scripts/verificar_automatizaciones.py --node-local
```

La alternativa con Docker para Node y los criterios de verificación están en [docs/automatizaciones.md](docs/automatizaciones.md).

## Estructura

| Ruta | Responsabilidad |
|---|---|
| backend/ | Motor, API, adaptadores y migraciones |
| web/ | Cliente HTTP, Streamlit y dependencias |
| automation/ | Plantillas desactivadas de n8n y Apps Script |
| config/ | Perfil ficticio y lista de archivos autorizados |
| tests/ | Fixtures y regresiones |
| scripts/ | Inicio y verificación |
| docs/ | Arquitectura, versiones, licencias y controles |
| .github/workflows/ | Integración continua sin credenciales externas |

## Seguridad y licencias

El repositorio está preparado para consulta pública como portafolio; la aplicación de demostración permanece local. El código propio se ofrece bajo la licencia MIT (consulte [LICENSE](LICENSE)); los componentes de terceros conservan sus licencias. La licencia no incluye datos, credenciales ni la instalación personal. La instalación privada y sus datos no forman parte del proyecto visible.

La auditoría de las versiones Python del lock reporta un aviso residual en Pillow 13.0.0, sin versión corregida registrada a la última consulta. Consulte [la revisión de seguridad](docs/seguridad.md), [SECURITY.md](SECURITY.md) y [licencias de terceros](docs/licencias.md). No se afirma una certificación de seguridad. El entorno publicado es una demo local, no está diseñado ni validado para uso productivo.

Más información: [versiones](docs/versions.md), [perfil de demo](docs/perfil_demo.md), [City Web](docs/web_demo.md), [historial de cambios](CHANGELOG.md) y [desarrollo](CONTRIBUTING.md).
