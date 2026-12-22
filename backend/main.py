from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routers import scores, macro, stress
from src.data import load_panel
from src.pipeline import build_all
from state import model_state


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Downloading data and fitting the model...")
    model_state["payloads"] = build_all(load_panel())
    model_state["ready"] = True
    print("Model ready.")
    yield
    model_state.clear()


app = FastAPI(title="Sovereign Risk Monitor", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(scores.router, prefix="/api/scores", tags=["scores"])
app.include_router(macro.router,  prefix="/api/macro",  tags=["macro"])
app.include_router(stress.router, prefix="/api/stress", tags=["stress"])


@app.get("/")
def root():
    return {
        "status": "Sovereign Risk Monitor API running",
        "models_ready": model_state.get("ready", False),
    }


@app.get("/api/meta")
def meta():
    return model_state["payloads"]["meta"]
