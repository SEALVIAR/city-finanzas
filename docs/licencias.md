# Avisos y dependencias de terceros

El titular eligió la licencia MIT para el código propio de City; véase LICENSE. Permite uso, modificación y redistribución, incluso comercial, conservando los avisos exigidos. No se relicencian componentes de terceros ni se presupone titularidad de aportes ajenos. Los datos, credenciales, modelos, imágenes y la instalación personal no se publican. Este inventario técnico no es dictamen jurídico.

No se incorporan fuentes ni archivos binarios de bibliotecas, imágenes de contenedor, pesos de modelo, certificados ni herramientas al repositorio. Las dependencias se instalan aparte. Sus avisos y condiciones originales deben mantenerse; antes de redistribuir una imagen, instalador, ruedas o una versión pública se exige revisión específica, incluyendo bibliotecas vendorizadas y sistema operativo.

## Dependencias Python fijadas (08R.4)

Licencias declaradas por los metadatos de las 44 distribuciones instaladas en Python 3.12.16 Linux, cotejadas con el lock. Cuando se declaró BSD genérica se examinó el texto local de licencia. El recuento de avisos es el de archivos LICENSE/NOTICE dentro del dist-info de la rueda de esta plataforma, no un inventario exhaustivo de componentes internos (especialmente NumPy, PyArrow, Streamlit y Pillow). Para otras plataformas conservar los avisos correspondientes.

| Distribución | Versión | Licencia declarada | Archivos de aviso en dist-info |
|---|---|---|---:|
| altair | 6.4.0 | BSD-3-Clause | 1 |
| anyio | 4.17.0 | MIT | 1 |
| attrs | 26.1.0 | MIT | 1 |
| blinker | 1.9.0 | MIT | 1 |
| cachetools | 6.2.6 | MIT | 1 |
| certifi | 2026.11.20 | MPL-2.0 | 1 |
| charset-normalizer | 3.5.3 | MIT | 1 |
| click | 8.5.1 | BSD-3-Clause | 1 |
| gitdb | 4.0.12 | BSD-3-Clause | 1 |
| GitPython | 3.2.1 | BSD-3-Clause | 2 |
| h11 | 0.16.0 | MIT | 1 |
| idna | 3.22 | BSD-3-Clause | 1 |
| itsdangerous | 2.2.0 | BSD-3-Clause | 1 |
| Jinja2 | 3.1.6 | BSD-3-Clause | 1 |
| jsonschema-specifications | 2025.9.1 | MIT | 1 |
| jsonschema | 4.26.0 | MIT | 1 |
| MarkupSafe | 3.0.4 | BSD-3-Clause | 1 |
| narwhals | 2.31.0 | MIT | 1 |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | 17 |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | 3 |
| pandas | 2.3.3 | BSD-3-Clause | 1 |
| pillow | 13.0.0 | MIT-CMU | 1 |
| plotly | 6.5.0 | MIT | 1 |
| protobuf | 6.33.6 | BSD-3-Clause | 1 |
| pyarrow | 26.0.0 | Apache-2.0 | 2 |
| pydeck | 0.9.4 | Apache-2.0 | 1 |
| python-dateutil | 4.0.0 | BSD-3-Clause | 2 |
| python-multipart | 0.0.37 | Apache-2.0 | 1 |
| pytz | 2026.6 | MIT | 1 |
| referencing | 0.37.0 | MIT | 1 |
| requests | 2.34.2 | Apache-2.0 | 2 |
| rpds-py | 2026.9.1 | MIT | 1 |
| smmap | 5.0.3 | BSD-3-Clause | 1 |
| starlette | 1.11.2 | BSD-3-Clause | 1 |
| streamlit | 1.66.1 | Apache-2.0 | 0 |
| tenacity | 9.2.1 | Apache-2.0 | 1 |
| toml | 0.10.2 | MIT | 1 |
| tornado | 6.6.2 | Apache-2.0 | 1 |
| typing_extensions | 4.16.0 | PSF-2.0 | 1 |
| tzdata | 2026.6 | Apache-2.0 | 2 |
| urllib3 | 2.8.1 | MIT | 1 |
| uvicorn | 0.58.0 | BSD-3-Clause | 1 |
| watchdog | 6.0.0 | Apache-2.0 | 1 |
| websockets | 17.4 | BSD-3-Clause | 1 |

Streamlit 1.66.1 declara Apache-2.0 en sus metadatos; no apareció un archivo LICENSE/NOTICE en su dist-info instalado, por lo que se conserva la referencia a su [repositorio oficial](https://github.com/streamlit/streamlit). Para cada paquete, consultar también sus archivos de licencia y metadatos de la versión fijada; no copiar los binarios al repositorio. Certifi declara MPL-2.0; NumPy declara una combinación de licencias y trae 17 archivos de avisos. No se interpreta como una licencia del código propio.

## Herramientas y servicios (no redistribuidos)

| Componente | Referencia | Condición del ensayo |
|---|---|---|
| Python 3.12.16 | [PSF y licencias históricas](https://docs.python.org/3/license.html) | Instalación mediante imagen pública |
| SQLite, biblioteca del intérprete | [Dominio público del núcleo](https://www.sqlite.org/copyright.html) | No se versiona binario ni libro |
| Node 24.24.0 | [Licencia MIT y avisos de terceros](https://github.com/nodejs/node/blob/main/LICENSE) | Pruebas offline, sin npm |
| Docker Desktop | [Condiciones de Docker Desktop](https://docs.docker.com/subscription-billing/desktop-license/) | Uso personal/educativo; revisar si cambia el uso |
| n8n Community | [Sustainable Use License](https://github.com/n8n-io/n8n-docs/blob/main/docs/n8n-community-license/README.md) y [FAQ](https://support.n8n.io/article/can-i-use-your-license-for-my-use-case) | Sólo plantilla propia desactivada; sin código/binarios n8n ni servicio |
| Ollama | [MIT](https://github.com/ollama/ollama/blob/main/LICENSE) | Adaptador de referencia, no instalado en el ensayo |
| Qwen3-4B original | [Apache-2.0](https://huggingface.co/Qwen/Qwen3-4B/blob/main/LICENSE) | No se incluyen artefacto cuantizado, pesos ni manifiesto; no se afirma su licencia específica |
| Google Apps Script/Sheets y Telegram | Términos propios de servicios | Plantilla bloqueada, sin cuentas ni OAuth; no se usan en el ensayo |

Las licencias de las herramientas externas se revisaron como referencias de alcance, no mediante inspección de sus instalaciones productivas o versiones binarias. Debian y todas las dependencias nativas y transitivas dentro de la imagen requerirán un análisis específico si se distribuye la imagen. La publicación del código de portafolio no incluye imágenes ni redistribución de dependencias. La redistribución de componentes de terceros o el cambio de alcance requiere revisión separada. Véase https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository.
