from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.db.database import init_db
from app.api.routes_generate import router as generate_router
from app.api.routes_runs import router as runs_router
from app.api.routes_debug import router as debug_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="AI Presentation Agent", lifespan=lifespan)

app.include_router(generate_router)
app.include_router(runs_router)
app.include_router(debug_router)
