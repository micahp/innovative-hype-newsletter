"""Isolated public inference service; no access to editorial/verdict APIs."""
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ConfigDict

from engine import Engine, MODELS

log = logging.getLogger("playground")
gate = Lock()
engine = None

@asynccontextmanager
async def lifespan(app):
    global engine
    engine = Engine()
    engine.preload()
    yield

app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

class Generation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: Literal["early-modern-english", "vintage-english"]
    prompt: str = Field(min_length=1, max_length=4000)
    max_new: int = Field(default=96, ge=1, le=256)
    temperature: float = Field(default=0.9, ge=0, le=2)
    top_p: float = Field(default=0.9, gt=0, le=1)
    seed: int = Field(default=42, ge=0, le=2147483647)

@app.get("/research.html", include_in_schema=False)
def page():
    return FileResponse(Path(__file__).resolve().parents[1] / "web/research.html")

@app.get("/api/research/health")
def health():
    return {"ready": engine is not None and set(engine.models) == set(MODELS),
            "models": {k: v[0] for k,v in MODELS.items()}}

@app.post("/api/research/generate")
def generate(body: Generation):
    if not body.prompt.strip():
        raise HTTPException(400, "Enter a nonblank prompt.")
    if not gate.acquire(blocking=False):
        raise HTTPException(429, "The model is busy. Please retry shortly.")
    try:
        started = monotonic()
        result = engine.generate(body.model, body.prompt, body.max_new, body.temperature, body.top_p, body.seed)
        result["seconds"] = round(monotonic() - started, 2)
        return result
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        log.exception("Inference failure")
        raise HTTPException(500, "Inference failed; no substitute output was generated.") from exc
    finally:
        gate.release()
