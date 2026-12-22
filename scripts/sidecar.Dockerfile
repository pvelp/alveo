FROM ghcr.io/astral-sh/uv:0.13.14-python3.13-trixie-slim@sha256:46bc0916a30aded96609f43290be9dd00e74ebc6e9a6cb70adc021205b17641a AS builder
ENV UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never PYTHONDONTWRITEBYTECODE=1
ADD python.tar /opt/runtime/
RUN --mount=type=bind,from=wheelhouse,target=/wheels \
    --mount=type=bind,target=/inputs \
    uv venv --python /opt/runtime/bin/python3.13 /opt/alveo && \
    uv pip install --no-cache --python /opt/alveo/bin/python --no-index --no-build \
        --find-links /wheels --require-hashes -r /inputs/sidecar-requirements.txt && \
    uv pip install --compile-bytecode --no-cache --python /opt/alveo/bin/python --no-deps /inputs/*.whl && \
    /opt/alveo/bin/python -I -c 'import alveo.server.app, uvicorn'

# Remove the build-only package manager from the staged interpreter.
RUN uv pip uninstall --python /opt/runtime/bin/python3.13 --break-system-packages pip

FROM gcr.io/distroless/cc-debian13:nonroot@sha256:147226966a55b5d45e282d5c504872f2b0abcc2ef2a3a7eba44f8e175f872bdd
ENV PYTHONDONTWRITEBYTECODE=1
COPY --from=builder /opt/runtime /opt/runtime
COPY --from=builder /opt/alveo /opt/alveo
USER 65532:65532
RUN ["/opt/runtime/bin/python3.13", "-I", "-c", "import importlib.util,sys; sys.exit(importlib.util.find_spec('pip') is not None)"]
RUN ["/opt/alveo/bin/python", "-I", "-c", "import importlib.util,sys; sys.exit(importlib.util.find_spec('pip') is not None)"]
RUN ["/opt/alveo/bin/python", "-I", "-c", "import os, sqlite3, sys, alveo.server.app, uvicorn; from alveo.storage import supports_fixed_wal; print(os.getuid(), sys.version, sqlite3.sqlite_version); sys.exit(os.getuid() != 65532 or not supports_fixed_wal())"]
RUN ["/opt/alveo/bin/alveo", "doctor", "--json"]
RUN ["/opt/alveo/bin/alveo", "sidecar", "serve", "--help"]
ENTRYPOINT ["/opt/alveo/bin/alveo"]
CMD ["sidecar", "serve", "--config", "/run/alveo/config.json"]
