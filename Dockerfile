FROM python:3.11-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.11.26 /uv /bin/
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
# Dependencies first, so that code changes do not reinstall them
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY README.md LICENSE ./
COPY src src
RUN uv sync --locked --no-dev --no-editable

FROM python:3.11-slim
COPY --from=build /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH"
RUN useradd --system --uid 999 app
USER app
EXPOSE 8000
CMD ["uvicorn", "pdf_tables.api:app", "--host", "0.0.0.0", "--port", "8000"]
