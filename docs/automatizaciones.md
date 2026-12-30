# Automatizaciones consolidadas — 08R.2.4

## Frontera y alcance
El flujo de referencia 07 v1.1.0 proviene de una entrega del agente local. Aquí se conserva como plantilla despublicada y se prueba su lógica sin ejecutar n8n, Google Apps Script en la nube, Telegram, OAuth ni Ollama.

- `automation/n8n/city.workflow.template.json`: los 24 nodos, 23 conexiones de origen y las nueve funciones de nodos Code; fuente única (no duplicar los archivos JS que en la referencia eran copias). Se regeneraron identificadores estructurales, se mantuvieron sus tipos/versiones de nodo, sus ramas, etiquetas, relecturas, botones, política de guardado y ausencia de reintento. Conserva el disparador programado como referencia, pero está deshabilitado. Todas las acciones HTTP/Telegram están deshabilitadas (11 nodos de IO/horario en total). active=false, pinData vacío, sin referencias de credenciales. Los destinos HTTP son exclusivamente .invalid, la configuración es ficticia y la ejecución manual falla cerrada. Los resultados deben declarar ENSAYO_INTEGRACION, no otro entorno.
- `automation/apps_script/Code.gs`: lógica original de captura durable, normalización, idempotencia, acuse y recuperación. Se mantiene el código de adaptadores de referencia para no reconstruirlo, pero el guard DESPLIEGUE_HABILITADO=false impide acceder a los servicios de Apps Script y Telegram, a la configuración y a los activadores, antes de invocar cualquier servicio. El URL público de la API de Telegram es parte del adaptador no ejecutable; nunca se usa en las pruebas.
- `automation/apps_script/properties.example.json`: nombres de propiedades, valores vacíos. No incluye manifest/credenciales de despliegue. No copiar datos reales ni cambiar la bandera para ejecutar en Google.
- La plantilla **no es un workflow funcional importable para procesamiento real**. Aunque pueda visualizarse como grafo, no se importa/activa en esta etapa. Para pruebas, el código de configuración se desbloquea exclusivamente en memoria en el verificador, no se editan los archivos.

## Contrato y pruebas
Apps Script conserva 22 columnas de cola. El nodo Seleccionar mensaje prepara exactamente los nueve campos de la entrada HTTP del backend; se relee y valida la fila. El backend determinista contabiliza y reserva la notificación; los nodos validan tipo de resultado y reserva, preparan botones y recibos, verifican estado terminal y cierran sólo L:R sin alterar datos de origen ni acuse.

El verificador ejecuta 86 pruebas anteriores; luego Python genera tres vectores desde HTTP real de una fixture nueva, con credencial temporal, autorización demo y respuesta IA simulada. Comprueba el único nuevo movimiento, ninguna contabilización para menú/propuesta y que la reejecución no duplica. El servidor y directorio temporal se cierran antes de ejecutar Node. Node comprueba 36 casos de workflow y 21 de Apps Script (33 y 19 adaptados de la referencia, más 3 y 2 guardas nuevas); tres casos interlenguaje cotejan la salida de normalizar/seleccionar, la solicitud exacta enviada al backend, el recibo preparado, el cierre y el resultado de la reejecución. Son 60 pruebas JS, incluidos los tres casos de contrato y sus comprobaciones Python: total 146 regresiones.

## Ejecutar sin servicios reales
Desde un checkpoint nuevo, con el entorno virtual Python de la etapa Web (no necesita reinstalar dependencias; ver README). Node.js 24.24.0 es la versión de referencia probada para ejecutar el JavaScript, no un requisito de n8n productivo. No se usa npm ni paquetes adicionales.

Si Node está instalado:

```
python -B scripts/verificar_automatizaciones.py --node-local
```

Si no está instalado, alternativa Docker Desktop: descargar la imagen pública Node en un paso separado (`docker pull node:24.24.0-bookworm-slim`), luego usar `--docker`. No arrancar n8n ni contenedores de City. El verificador usa un contenedor temporal con red deshabilitada, FS y montaje de sólo lectura, sin capacidades adicionales y sin token de escritor. Copia siete archivos JS/JSON/GS permitidos a un directorio temporal y sólo monta ese directorio. Los vectores sintéticos se pasan por stdin; no se monta la base, el estado ni .venv. No se monta Docker socket. El modo Docker no se ejecutó en el entorno de auditoría inicial; el operador confirmó posteriormente el marcador de automatizaciones en Windows. Si falla el pull o el montaje, informar el error sin reemplazar versiones automáticamente.

Resultado esperado: CITY_WEB_08R_2_3_VERIFICADO, WORKFLOW_OFFLINE_OK: 36/36, APPS_SCRIPT_OFFLINE_OK: 21/21, CONTRATO_AUTOMATIZACION_OK: 3/3, AUTOMATIZACIONES_OFFLINE_OK: 60/60 y CITY_AUTOMATIZACION_08R_2_4_VERIFICADO.

## Límites
Las pruebas Node evalúan los bloques originales con dobles de contexto y servicios, no el motor de ejecución n8n ni sus nodos HTTP/Telegram. Los adaptadores reales de Google, OAuth y Telegram no fueron probados aquí. No se pretende una nueva instalación productiva. La instalación integrada local y su Compose corresponden a 08R.3; la revisión precommit/secretos/licencias a 08R.4. El código de plantilla forma parte del portafolio bajo MIT; la activación de servicios reales no está configurada ni validada en esta demostración.
