# City — Personal finance

[Español](README.md) · [MIT license](LICENSE) · [CI runs](https://github.com/SEALVIAR/city-finanzas/actions/workflows/ci.yml)

City is an open-source portfolio project that brings together a deterministic financial engine, SQLite, an HTTP API, a Streamlit dashboard and reference automation workflows. The project originated in a personal finance management problem; this repository contains a sanitized, reproducible demonstration.

**Reference release: v0.1.0.** The demo uses synthetic data and is read-only. It is not a production installer.

## Try the demo

Requirements: Git, Docker with Compose v2, and an initial internet connection for dependency downloads.

```sh
git clone https://github.com/SEALVIAR/city-finanzas.git
cd city-finanzas
docker compose -p city08r-demo up -d --build --wait
docker compose -p city08r-demo exec -T demo /opt/city-venv/bin/python -B scripts/verificar_demo_http.py
```

Open [http://127.0.0.1:18501](http://127.0.0.1:18501). The demo includes 35 fictional transactions and 9 synthetic accounts. The expected net worth is COP 30,980.81. The verification command should report `CITY_DEMO_HTTP_VERIFICADO`.

Stop with `docker compose -p city08r-demo down`. No Telegram, Google, n8n or Ollama accounts are required. The database is temporary; do not use real financial records or expose the demo to a network.

## Design and engineering

```mermaid
flowchart TD
    U["Local browser"] --> W["Streamlit + Plotly"]
    W --> A["Read-only HTTP API"]
    A --> F["Deterministic financial engine"]
    F --> D[("SQLite / synthetic fixture")]
```

- Integer cents, traceable transactions and schema migrations; financial rules are separate from AI proposals.
- Explicit profile validation, idempotency and a read-only boundary in the demo.
- Disabled n8n and Apps Script templates, tested against synthetic contracts offline.
- 44 pinned Python dependencies, disposable fixtures and a Docker Compose smoke test.

## Testing and documentation

The initial consolidation verified 146 regression tests (16 core, 52 backend, 18 UI and 60 offline JS/contract tests). For the exact results, later dependency changes and local test commands, see the [Spanish README](README.md).

The CI workflow runs the tree checks and full synthetic regression suite, then independently builds and verifies the Docker demo. Consult [actual runs](https://github.com/SEALVIAR/city-finanzas/actions/workflows/ci.yml) rather than assuming CI has passed.

- [Architecture and demo](docs/compose_demo.md)
- [Version matrix](docs/versions.md)
- [Automation contracts](docs/automatizaciones.md)
- [Security policy](SECURITY.md), [security review](docs/seguridad.md)
- [Development](CONTRIBUTING.md), [changelog](CHANGELOG.md)

## Boundaries

No private financial information, credentials, effective production configuration or historical files are included. The Pillow dependency has a documented residual advisory; this demonstration is designed for local, synthetic use, not production. Dependency licenses remain separate from the MIT license of City's own code.
