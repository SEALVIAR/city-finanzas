# Versiones de referencia (08R.4, candidata)

| Elemento | Versión |
|---|---|
| City integrado | v0.1.0 propuesta; no hay tag |
| City04 | v0.1.1 (núcleo y esquema 3) |
| Agent de origen | v1.1.0-prod.1 (adaptación demo del backend, no esa instalación) |
| Web de origen | v0.2.0; contrato HTTP v0.1 (integración, cliente y UI demo) |
| Contrato de autorización demo | city08r-demo-1 |
| Streamlit | 1.66.1 (seguridad 08R.4; origen 1.52.2) |
| Pillow | 13.0.0 (riesgo residual documentado) |
| PyArrow | 26.0.0 (compatibilidad) |
| Plotly | 6.5.0 |
| Dependencias Web fijadas | 44 versiones en web/requirements.lock.txt |
| Workflow n8n de origen | v1.1.0 (plantilla offline, 24 nodos) |
| Apps Script de origen | cierre 07 (plantilla bloqueada) |
| Node de pruebas offline | 24.24.0 (sin npm) |
| Python de referencia | 3.12; imagen propuesta python:3.12.16-slim-bookworm |
| Docker Compose | v2; 08R.3 confirmada; nueva candidata 08R.4 pendiente |
| SQLite | >= 3.37 |

El campo version de la salud del agente conserva la versión interna del código de origen por compatibilidad; entorno ENSAYO_INTEGRACION identifica esta adaptación. No equivale a una versión integrada publicada.
Las tres migraciones se verifican por bytes. No editarlas ni convertir sus finales de línea; .gitattributes preserva los bytes. Los ocho archivos del núcleo conservan las huellas de las referencias.

El Dockerfile fija una etiqueta con parche y distribución, no un digest inmutable. La disponibilidad se confirmó en 08R.3; digest efectivo no registrado. El lock Python fija versiones, no hashes de ruedas.
