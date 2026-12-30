# Revisión precommit de seguridad (08R.4)

## Alcance

Auditoría original de la candidata privada (08R.4), ampliada para la consulta pública del código fuente en 08R.5. La demostración sigue siendo local, sintética y no productiva. El origen es la versión de 08R.3 confirmada en Windows. Se verifica el árbol exacto permitido (no sólo .gitignore), las plantillas ficticias y las fronteras de acceso. No se inspeccionó ni probó la instalación efectiva, ni se creó remoto durante la revisión.

Desde la raíz limpia, Python 3.12 o superior, sólo biblioteca estándar:

    python -B scripts/verificar_seguridad.py

El marcador CITY_ARBOL_08R_4_VERIFICADO indica que la lista de rutas, el contenido de texto, los patrones de secretos y ciertas fronteras de las plantillas concuerdan. **No certifica ausencia de vulnerabilidades o secretos**. El manifiesto config/archivos_repo.txt debe revisarse expresamente al añadir archivos. Antes de un commit se cotejará además el índice Git (nunca usar el ignore como única defensa). La opción --con-git sólo omite el directorio .git; no revisa historial ni índice. Nunca mostrar credenciales, incluso durante un hallazgo.

- Sólo datos de ejemplo y fixtures sintéticas; IDs de cuentas empiezan por demo_. Los IDs numéricos de prueba están documentados como ficticios y el workflow usa UUID estructurales regenerados. No se encuentran hojas reales, bases, respaldos, configuración efectiva ni documentos privados de continuidad.
- Props de Apps Script vacías; guard de despliegue falso; workflow inactivo, sin credenciales ni pinData, todos los nodos de IO/horario deshabilitados, URLs .invalid. No hay conexión a servicios reales.
- Detector complementario detect-secrets 1.5.0: las nueve coincidencias originales fueron ocho SHA-256 de referencia del núcleo y un campo de prueba ficticio. No se utiliza una línea de base que excluya secretos futuros. El detector final mantiene esas nueve coincidencias revisadas.
- Nueve pruebas negativas del control (archivo/directorio inesperados, enlace, falso token, perfil, propiedades, workflow, IO habilitado y faltante) pasan. En repositorio Git exclusivamente desechable fuera del árbol se verificaron 19 exclusiones y 8 rutas admitidas; sin crear el repositorio City ni commits.
- .gitignore es una segunda defensa. .dockerignore permite el contexto mínimo; Dockerfile copia explícitamente código/fixture. No copiar la instalación existente a la carpeta.
- Demo: API sólo loopback, credenciales lector/escritor efímeras distintas, escritura bloqueada, SQLite y huellas verificadas, puerto Web publicado sólo en loopback, contenedor no root, FS raíz RO, sin capabilities ni montajes de datos. No se afirma aislamiento OS entre API y UI ni firewall de salida. La API también carece de autorización productiva.

## Auditoría de dependencias — 30/12/2026

Herramienta pip-audit 2.10.1 (servicio de vulnerabilidades PyPI) ejecutada sobre los pines, sin actualizar ni instalar paquetes del árbol desde el auditor. Son consultas de dependencias públicas, no datos de City.

| Candidata | Distribuciones consultadas | Registros de aviso |
|---|---:|---:|
| 08R.3 confirmada | 37 | 47 en dos paquetes (incluye 2 duplicados de Streamlit) |
| 08R.4 candidata | 44 | 1 en Pillow |

Cambios justificados: Streamlit 1.52.2 -> 1.66.1 (primera versión publicada consultada que admite Pillow 13), Pillow 12.3.0 -> 13.0.0, PyArrow 27.0.0 -> 26.0.0 (rango exigido por Streamlit), siete transitivas adicionales fijadas. No se modificó el código funcional del motor, API, UI ni automatizaciones. Se instalaron todas las versiones en venv Linux y se verificaron pip check, 86 pruebas de regresión y el flujo integrado HTTP/WebSocket. Se mantienen los mismos puertos y datos sintéticos.

**Riesgo residual: CVE-2026-137940 en Pillow 13.0.0.** La base PyPI no informó versión corregida. El aviso concierne un fallo de disponibilidad al operar ciertos datos de imagen con ImageMath. City no importa PIL ni ImageMath ni tiene una ruta de usuario de carga de imágenes en su UI; no se prueba explotabilidad ni se afirma riesgo nulo. La aceptación original se limitó al repositorio privado y demo local. En la revisión de portafolio (08R.5) se consultaron otra vez las 44 versiones exactas mediante la API pública JSON de PyPI: 44/44 respuestas, un único aviso, GHSA-rr9w-vmjp-9cg9 (CVE-2026-137940), sin versión corregida registrada. Hacer visible el código fuente no equivale a desplegar la aplicación. El titular aceptó explícitamente el riesgo residual para publicar el código fuente bajo MIT, con la demostración prevista exclusivamente local y sintética, sin archivos no confiables, exposición de red exterior ni producción. Esta es una limitación del alcance probado y recomendado, no una restricción adicional de la licencia MIT. Reauditar antes de ampliar el uso y actualizar Pillow cuando exista corrección publicada. No se ignora el aviso: pip-audit conserva salida 1.

Para reproducir la consulta en un entorno de auditoría aparte (opcional, necesita red pública):

    python -m venv "$HOME/CityAudit_08R_4"
    & "$HOME/CityAudit_08R_4/Scripts/python.exe" -m pip install pip-audit==2.10.1
    & "$HOME/CityAudit_08R_4/Scripts/python.exe" -m pip_audit -r web/requirements.lock.txt --no-deps --disable-pip

Crear el entorno de auditoría FUERA del árbol permitido, en una ruta nueva. En Linux usar el Python correspondiente de bin/. La fuente cambia con el tiempo. No usar --ignore-vuln para forzar un aprobado. Ver https://github.com/pypa/pip-audit.

## Límites y condiciones de publicación

- El resultado sólo cubre 44 distribuciones Python fijadas; no constituye auditoría completa de CVE del sistema operativo, Docker Engine, dependencias nativas de ruedas, Node, n8n, Ollama o entorno productivo. La imagen base sólo está fijada por etiqueta, no digest, y el lock no contiene hashes de ruedas. Docker no está disponible en el entorno de revisión; no se ha hecho un scan de la imagen. No redistribuir imágenes ni afirmar garantía de seguridad.
- No se debe utilizar el código con datos reales, abrir puertos a internet, desplegar las plantillas, ni cambiar los flags de autorización.
- La candidata 08R.4 fue confirmada en Docker Desktop por el operador. Antes de la primera publicación se coteja la historia de Git con los archivos previamente revisados y se comprueba la clonación local. No se crea ni publica remoto sin autorización explícita. Se mantiene la documentación de vulnerabilidades, ver SECURITY.md.
