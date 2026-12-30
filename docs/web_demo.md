# City Web: consolidación de la interfaz (08R.2.3)

## Origen y separación

La interfaz web08.py proviene de la candidata v0.2.0. Las seis páginas (Inicio, Cuentas, Ingresos y gastos, Movimientos, Tarjetas y obligaciones, Cobertura histórica), las gráficas Plotly, formato COP, estilos, filtros y paginación conservan la lógica de presentación aprobada. Sólo se adaptan seis funciones: perfil, cliente, fechas_periodo, rango, fecha_saldo y main (selección/validación del entorno y metadatos). El tema original está en web/.streamlit/config.toml; se agrega bind loopback. CORS/XSRF siguen habilitados, telemetría deshabilitada.

La UI no importa sqlite3, city04 ni módulos de escritura. Usa web/cliente08.py y el contrato compartido backend/contrato08.py. No se copia el backend standalone de la antigua etapa Web ni se duplica el motor. Sólo se admite explícitamente CITY08_MODO=LOCAL_INTEGRACION y un puerto y token de lectura efímeros; no hay valores predeterminados ni modo producción. La conexión usa 127.0.0.1 y X-City-Web-Token. El token del escritor no funciona en esa ruta. Un error de modo, credencial o configuración impide consultar y mostrar indicadores. Las fechas económicas y de corte provienen de la salud de la API; el mes de corte es un filtro inicial del histórico, no evidencia de cobertura. Los montos se formatean desde enteros en centavos; las consultas financieras se realizan en el motor.

## Dependencias

- web/requirements.txt: dos dependencias directas del código de referencia.
- web/requirements.lock.txt: 44 versiones exactas documentadas en la candidata 08R.4, incluidas transitivas. Instalar desde este segundo archivo en un entorno virtual nuevo.
- Python 3.12 como referencia; pip check y coincidencia de los 44 paquetes verificadas en Linux. La resolución de paquetes binarios de Windows comprobada en 08R.2.3 correspondía al lock anterior; no se afirma compatibilidad directa del nuevo lock con CPython 3.14 Windows x64. El ensayo recomendado usa el contenedor Linux.
- No se versiona .venv ni se empaquetan ruedas de terceros. Los permisos/licencias de terceros se registran en docs/licencias.md y el riesgo residual en docs/seguridad.md. Fijar versiones no certifica ausencia de vulnerabilidades; no es todavía un lock de hashes de distribución.

## Pruebas

scripts/verificar_web.py comprueba el entorno virtual, las versiones, pip check e importaciones de UI/configuración. Luego ejecuta el verificador del backend y las 18 pruebas AppTest. En un proceso aislado elimina variables del proyecto, de Streamlit y proxies heredados, usa un HOME/USERPROFILE temporal, crea dos fixtures sintéticas independientes y servidores HTTP efímeros en loopback. No habilita escritura. Los tokens de prueba son temporales. Se prueban navegación, montos y gráficas, filtros, paginación, cobertura con/sin registros, ausencia de importes ante error, modos no admitidos, credenciales separadas y huellas de los archivos de ensayo intactas (sin lateral). Se usan AppTest y HTTP reales, no una simulación de la API.

No se abrió un navegador gráfico ni se probó aquí el arranque con Docker, accesibilidad visual o interacción de navegador real. El arranque de demostración humana y Compose se incorporó en 08R.3: véase compose_demo.md. No ejecutar directamente streamlit run fuera de ese procedimiento. La UI actualmente no se configura para conectarse a contenedores ni al sistema instalado.

## Corrección HTTP de compatibilidad

La prueba local de Windows reportó WinError 10053 en un POST a una ruta legada rechazada. Se comprobó en Linux que el servidor anterior podía responder y cerrar con cuerpo pendiente; no se reprodujo el error específico de Windows. La corrección consume y descarta, sin interpretar, sólo un cuerpo rechazado de longitud inequívoca (máximo 16 KiB y un segundo total); marca cuerpos ya leídos, conserva códigos de rechazo, no amplía cuerpos aceptados, no cambia autorización ni ejecuta operaciones rechazadas. No se añade un reintento de escritura. Se prueba rechazo HTTP con cabeceras y cuerpo separados (siete casos) y descarte acotado. Total de regresiones: 16 núcleo + 52 backend + 18 UI = 86. Marcador 08R.2.3 confirmado por el operador en Windows.
