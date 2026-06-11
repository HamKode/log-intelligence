from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from app.schemas.log_schema import LogEntry, BulkLogRequest, LogQueryResponse, LogQueryParams
from app.core.redis_client import get_redis, LogStream
from app.core.config import settings
import redis.asyncio as aioredis
import structlog

logger = structlog.get_logger()
router = APIRouter(prefix="/api/v1", tags=["Log Ingestion"])


def verify_api_key(api_key: str):
    """Simple API key check — production mein DB se verify karo"""
    # TODO: Replace with proper DB lookup + rate limiting
    if not api_key or len(api_key) < 10:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return True


# ─── Single Log ──────────────────────────────────────────────────────────────
@router.post("/logs", summary="Single log ingest karo")
async def ingest_single_log(
    log: LogEntry,
    api_key: str,
    redis: aioredis.Redis = Depends(get_redis),
):
    """
    Single log entry submit karo.
    Yeh Redis Stream mein push ho jaata hai — 
    background worker utha ke process karta hai.
    """
    verify_api_key(api_key)
    
    # Redis Stream mein push karo
    # Note: Sync redis use kar rahe hain yahan simplicity ke liye
    # Production mein async redis stream helper banao
    from app.core.redis_client import get_sync_redis
    sync_r = get_sync_redis()
    stream = LogStream(sync_r)
    
    msg_id = stream.add_log(log.to_redis_dict())
    
    logger.info("Log ingested", source=log.source, level=log.level, msg_id=msg_id)
    
    return {
        "status": "queued",
        "message_id": msg_id,
        "source": log.source,
    }


# ─── Bulk Ingest ─────────────────────────────────────────────────────────────
@router.post("/logs/bulk", summary="Bulk logs ingest karo (max 1000)")
async def ingest_bulk_logs(request: BulkLogRequest):
    """
    Multiple logs ek saath submit karo.
    SDK/agent se bulk bhejne ke liye use karo.
    """
    verify_api_key(request.api_key)
    
    from app.core.redis_client import get_sync_redis
    sync_r = get_sync_redis()
    stream = LogStream(sync_r)
    
    # Pipeline use karo — har log ke liye alag round-trip na karo
    pipe = sync_r.pipeline()
    for log in request.logs:
        pipe.xadd(
            name=settings.redis_stream_name,
            fields=log.to_redis_dict(),
            maxlen=100_000,
        )
    results = pipe.execute()
    
    logger.info("Bulk logs ingested", count=len(results))
    
    return {
        "status": "queued",
        "ingested": len(results),
        "first_id": str(results[0]) if results else None,
        "last_id": str(results[-1]) if results else None,
    }


# ─── Query ───────────────────────────────────────────────────────────────────
@router.get("/logs", response_model=LogQueryResponse, summary="Logs query karo")
async def query_logs(
    source: str = None,
    level: str = None,
    search: str = None,
    limit: int = 100,
    offset: int = 0,
):
    """ClickHouse se logs query karo with filters"""
    from app.core.clickhouse_client import query_logs as ch_query
    
    try:
        logs = ch_query(
            source=source,
            level=level,
            search=search,
            limit=limit,
            offset=offset,
        )
        return LogQueryResponse(
            logs=logs,
            total=len(logs),
            limit=limit,
            offset=offset,
        )
    except Exception as e:
        logger.error("Query failed", error=str(e))
        raise HTTPException(status_code=500, detail="Query failed")
