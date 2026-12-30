FROM python:3.12.16-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY web/requirements.lock.txt /tmp/requirements.lock.txt
RUN python -m venv /opt/city-venv \
    && /opt/city-venv/bin/python -m pip install --no-cache-dir --only-binary=:all: -r /tmp/requirements.lock.txt \
    && /opt/city-venv/bin/python -m pip check \
    && rm /tmp/requirements.lock.txt
COPY backend/*.py backend/
COPY backend/city04/*.py backend/city04/
COPY backend/migrations/*.sql backend/migrations/
COPY web/web08.py web/cliente08.py web/
COPY web/.streamlit/config.toml web/.streamlit/
COPY config/demo.example.json config/
COPY tests/fixtures/fixture_agente.py tests/fixtures/fixture_integracion08.py tests/fixtures/verificar_consultas_demo.py tests/fixtures/
COPY scripts/iniciar_demo.py scripts/verificar_demo_http.py scripts/
USER 10001:10001
CMD ["/opt/city-venv/bin/python", "-B", "scripts/iniciar_demo.py", "--contenedor"]
