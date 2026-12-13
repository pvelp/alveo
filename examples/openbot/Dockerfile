FROM ghcr.io/astral-sh/uv:0.13.14-python3.13-trixie-slim@sha256:46bc0916a30aded96609f43290be9dd00e74ebc6e9a6cb70adc021205b17641a
WORKDIR /opt/alveo
ENV UV_PYTHON_INSTALL_DIR=/opt/python UV_LINK_MODE=copy
COPY pyproject.toml uv.lock README.md README.ru.md LICENSE ./
COPY src/ src/
RUN uv python install 3.13.18 && uv sync --locked --managed-python --python 3.13.18 --extra sidecar --no-dev --no-editable
COPY examples/openbot/demo.py ./
ENV PATH="/opt/alveo/.venv/bin:${PATH}" PYTHONDONTWRITEBYTECODE=1 HOME=/run/alveo TMPDIR=/run/alveo
USER 65532:65532
CMD ["python", "demo.py", "serve"]
