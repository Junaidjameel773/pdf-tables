"""HTTP API."""

from fastapi import FastAPI

app = FastAPI(title="pdf-tables")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
