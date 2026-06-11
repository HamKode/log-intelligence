from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from app.core.config import settings
from app.api import ingest, health
import structlog
from nicegui import ui
from app.dashboard import build_ui

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Log Intelligence SaaS", env=settings.app_env)
    try:
        from app.core.clickhouse_client import init_clickhouse_tables
        init_clickhouse_tables()
        logger.info("ClickHouse tables ready")
    except Exception as e:
        logger.warning("ClickHouse init skipped (not connected?)", error=str(e))
    yield
    logger.info("Shutting down...")


app = FastAPI(
    title="Log Intelligence SaaS",
    description="Real-Time Log Intelligence & Alerting Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(ingest.router)

# NiceGUI dashboard at /dashboard
build_ui()
ui.run_with(app, mount_path="/dashboard", storage_secret="logintel-secret")
