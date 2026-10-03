from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.features import compare, contraindications, duplicates, photo, search

app = FastAPI(title="피부약 찾으세요", docs_url=None, redoc_url=None)
app.mount(
    "/static",
    StaticFiles(directory=Path(__file__).resolve().parent / "static"),
    name="static",
)

for feature in (search, photo, compare, contraindications, duplicates):
    app.include_router(feature.router)
