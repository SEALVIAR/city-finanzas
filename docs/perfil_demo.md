# Perfil de ensayo (08R.2.2)

## Arquitectura

- El motor financiero (backend/city04 y migraciones) mantiene las reglas originales y es único.
- backend/perfil.py valida y congela los parámetros de un ensayo ficticio a partir de config/demo.example.json. CITY_PROFILE es obligatorio; no hay fallback ni modo producción. Los nueve IDs demo_*, los alias, corte, fecha económica de la demo y conteos históricos son ficticios.
- backend/entorno_prod.py conserva su nombre para no romper imports; ahora verifica corte, marca del historial y apertura, huella del perfil, orígenes, conteos por revisión/uso, catálogo y migraciones contra la demo. No basta con que exista un archivo SQLite.
- backend/operar_demo.py exige montaje de escritura habilitado, copia independiente, coincidencia lógica, verificación de la base, confirmación AUTORIZO DEMO y archivo de autorización exclusivo. Su huella vincula perfil, apertura, ruta del libro, ruta de estado, configuración de captura e IA y contrato city08r-demo-1. No hay habilitación vía HTTP. Las pruebas usan autorización sintética.
- Las consultas del agente y las de Web usan la fecha económica simulada; no confundirla con el reloj real que interviene en las validaciones de captura y los leases.
- HTTP del agente y HTTP Web permanecen separados: distinto encabezado/token; namespace /v1/web/ cerrado; consultas Web con SQLite mode=ro, query_only, transacciones de lectura y snapshot. La lectura no habilita escritura. Las operaciones contables pasan por City04.
- IA: salida propuesta, validación determinista, confirmación/cancelación e idempotencia. La función de transporte al modelo está bloqueada; las pruebas usan un doble. No existe comunicación con Telegram, Google, n8n ni Ollama.

## Parámetros y estado

El verificador borra variables CITY_*, CITY08_* y proxies heredados en su propio proceso, fija CITY_PROFILE a la plantilla, y las pruebas crean rutas temporales CITY_STATE, fixtures, tokens aleatorios o literales de prueba, y CITY_WRITE_MOUNT=0 por defecto. Se habilita 1 exclusivamente en casos de prueba. El perfil no es configuración efectiva de producción.

La configuración de captura y el registro lateral utilizan nombres específicos de demo: captura_demo.json y city08r_demo_lateral.sqlite3. El marcador escritura_demo_autorizada.json no es compatible con el contrato de producción. Las identidades numéricas del fixture son valores reservados para simulación local; no pertenecen a una cuenta utilizada en las pruebas.

## Alcance y límites

Esta etapa sólo verifica el backend en proceso y HTTP por 127.0.0.1; no tiene CLI de arranque operativo. Los módulos Python internos son APIs de confianza local, no interfaces de autorización para terceros. No se pretende resistir al administrador del proceso/archivos, ni se ha realizado todavía la auditoría de seguridad integral. Ningún archivo de producción fue utilizado, y esta adaptación no es un reemplazo del backend instalado. En 08R.3 se definirá el montaje/aislamiento de Compose, el arranque reproducible, la referencia temporal para el ensayo y la configuración efectiva generada fuera de Git.
