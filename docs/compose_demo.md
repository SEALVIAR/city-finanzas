# Demostración reproducible (08R.3)

## Alcance y arquitectura

Se conserva byte por byte el código del núcleo, backend, UI, automatizaciones y sus pruebas aprobadas en 08R.2.4. No es un despliegue del agente supervisado: la automatización permanece como plantilla y pruebas offline. No se denomina versión v0.1.0 liberada.

    Navegador del equipo
        | 127.0.0.1:18501 (único puerto publicado)
        v
    Contenedor demo: Streamlit :8501
        | HTTP 127.0.0.1:<puerto efímero>, token lector
        v
    API original (modo integración, escritura bloqueada)
        | SQLite modo lectura + query_only
        v
    Fixture sintética nueva en /tmp (tmpfs)

Un contenedor, dos servicios lógicos: evita cambiar el bind loopback del backend y el cliente aprobado, ni requiere compartir secretos entre contenedores. El lanzador carga el perfil de ejemplo, migra y puebla una base nueva con la fixture aprobada, bloquea escritura, genera tokens distintos en ejecución y arranca Web. No monta directorios del anfitrión. Usuario no root, filesystem raíz de sólo lectura, sin capabilities, tmpfs acotado, sin privilegios nuevos. La red bridge no es un firewall de salida; no se configuran llamadas a cuentas reales, servicios externos ni telemetría Streamlit. Los tokens sólo existen durante el proceso y en control.json con permisos 0600 dentro del tmpfs; no se publican las credenciales ni se almacenan en el código o imagen. Los procesos comparten el mismo usuario del contenedor; la separación entre lector y escritor está en el contrato de la API y las guardas, no en aislamiento OS entre ellos. No constituye infraestructura para producción.

El Dockerfile instala las versiones del lock (44 desde 08R.4) en un entorno virtual; la etiqueta de imagen propuesta fija Python 3.12.16 y Debian bookworm, pero no un digest inmutable. La resolución de ruedas es dependiente de plataforma. La .dockerignore permite únicamente las rutas necesarias del código y fixture; no sustituye la auditoría integral de 08R.4.

## Instalación y verificación

1. Arrancar Docker Desktop. Crear una carpeta nueva y extraer el ZIP.
2. Desde la raíz city-finanzas:

    docker compose -p city08r-demo up -d --build --wait
    docker compose -p city08r-demo exec -T demo /opt/city-venv/bin/python -B scripts/verificar_demo_http.py

La primera orden descarga la imagen y las dependencias públicas si no están en caché. La verificación consulta HTTP real: salud, 12 consultas, cifras independientes (35 movimientos y 9 cuentas), rechazos de escritura, separación de tokens y SHA-256 del libro antes/después, sin archivos laterales ni estado de escritura. También abre una sesión WebSocket con el servidor real de Streamlit, comprueba las cuatro métricas y los dos gráficos, y ejecuta AppTest de Inicio contra la API viva; no sustituye una prueba visual de navegador. El resultado esperado final es CITY_DEMO_HTTP_VERIFICADO.

3. Abrir http://127.0.0.1:18501. En Inicio debe mostrarse «ENSAYO INTEGRACIÓN · SOLO LECTURA» y patrimonio $30.980,81, activos $31.130,81, pasivos $150,00 y resultado neto $980,81 (datos totalmente ficticios).
4. Apagar solamente el proyecto de ensayo:

    docker compose -p city08r-demo down

No usar docker system prune ni comandos del sistema City instalado. Al volver a encender el demo, se recrea la base desde cero. No se crea volumen persistente. Si falla la comprobación, no avanzar; enviar únicamente el error del demo (no mostrar archivos control.json ni tokens). Para diagnóstico: docker compose -p city08r-demo ps y docker compose -p city08r-demo logs --tail=60 demo.

## Estado de verificación

Se verificó en Linux local, sin Docker, el mismo lanzador y verificador sobre Python 3.12.16: instalación limpia de 37 versiones y pip check; arranque HTTP real, oráculo, escritura bloqueada, UI AppTest, apagado y eliminación de la carpeta temporal. Dockerfile y Compose son código preparado; la construcción y ejecución Docker Desktop, el mapeo de puerto y la comprobación visual se deben realizar en el equipo de ensayo. No se llama a producción ni se ejecutan otra vez las 146 pruebas ya verificadas de 08R.2.


## Corrección de importación 30/12/2026

El operador confirmó que el puerto 18501 respondía, pero Streamlit en Docker mostró ModuleNotFoundError: contrato08. El lanzador agregaba backend a sys.path del proceso padre y AppTest heredaba las rutas del verificador, no las del servidor hijo. Se fija PYTHONPATH al directorio backend del propio árbol en el entorno del hijo y se comprueban las importaciones en otro proceso con ese mismo entorno antes de arrancar Streamlit. No se modifica la API, la UI, el motor ni los permisos. Se añade al verificador una prueba WebSocket del servidor real con el protocolo de la versión Streamlit fijada. El marcador STREAMLIT_WEBSOCKET_REAL_OK exige cuatro métricas (incluido el patrimonio esperado) y dos gráficos; rechaza excepciones, alertas de error y finalización incorrecta.

La corrección y la comprobación completa se ejecutaron en Linux sin Docker. La verificación del contenedor en Windows sigue pendiente. Sustituir la candidata previa por la variante fixImport.

El operador confirmó CITY_DEMO_HTTP_VERIFICADO y el dashboard visual en Docker Desktop para fixImport de 08R.3. La nueva combinación de dependencias de 08R.4 pasa las pruebas Linux; repetir sólo el verificador de arranque y la comprobación visual del nuevo contenedor en Windows. Véase [seguridad](seguridad.md).
