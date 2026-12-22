FROM ghcr.io/astral-sh/uv:0.13.14-python3.13-trixie-slim@sha256:46bc0916a30aded96609f43290be9dd00e74ebc6e9a6cb70adc021205b17641a AS builder
WORKDIR /opt/alveo
ENV UV_PYTHON_INSTALL_DIR=/opt/python UV_LINK_MODE=copy
COPY pyproject.toml uv.lock README.md README.ru.md LICENSE ./
COPY src/ src/
RUN uv python install 3.13.18 && \
    uv sync --compile-bytecode --locked --managed-python --python 3.13.18 --extra sidecar --no-dev --no-editable && \
    uv pip uninstall --python "$(uv python find --system --managed-python 3.13.18)" --break-system-packages pip

FROM gcr.io/distroless/cc-debian13:nonroot@sha256:147226966a55b5d45e282d5c504872f2b0abcc2ef2a3a7eba44f8e175f872bdd
WORKDIR /opt/alveo
COPY --from=builder /opt/python /opt/python
COPY --from=builder /opt/alveo/.venv /opt/alveo/.venv
COPY examples/openbot/demo.py ./
ENV PATH="/opt/alveo/.venv/bin" PYTHONDONTWRITEBYTECODE=1 HOME=/run/alveo TMPDIR=/run/alveo
USER 65532:65532
RUN ["/opt/alveo/.venv/bin/python", "-I", "-c", "import alveo.server.app, uvicorn"]
CMD ["python", "demo.py", "serve"]
