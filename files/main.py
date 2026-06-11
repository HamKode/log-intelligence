from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from app.core.config import settings
from app.api import ingest, health
import structlog

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """App startup aur shutdown logic"""
    # Startup
    logger.info("Starting Log Intelligence SaaS", env=settings.app_env)
    
    try:
        from app.core.clickhouse_client import init_clickhouse_tables
        init_clickhouse_tables()
        logger.info("ClickHouse tables ready")
    except Exception as e:
        logger.warning("ClickHouse init skipped (not connected?)", error=str(e))
    
    yield  # App run karta hai yahan
    
    # Shutdown
    logger.info("Shutting down...")


app = FastAPI(
    title="Log Intelligence SaaS",
    description="""
    ## Real-Time Log Intelligence & Alerting Platform
    
    ### Features:
    - **Log Ingestion** — Single / Bulk via REST API
    - **Redis Streams** — High-throughput async pipeline  
    - **ML Anomaly Detection** — Isolation Forest per service
    - **LLM Summaries** — GPT-4o powered alert analysis
    - **Multi-channel Alerts** — Slack, Email, Webhook
    - **ClickHouse Storage** — Blazing fast log queries
    """,
    version="1.0.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Production mein restrict karo
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers register karo
app.include_router(health.router)
app.include_router(ingest.router)


@app.get("/")
async def root():
    return {
        "service": "Log Intelligence SaaS",
        "docs": "/docs",
        "health": "/health",
        "version": "1.0.0",
    }
