import redis.asyncio as aioredis
import redis as sync_redis
from app.core.config import settings
import structlog

logger = structlog.get_logger()

# ─── Async Redis client (FastAPI ke liye) ───────────────────────────────────
async def get_redis() -> aioredis.Redis:
    """FastAPI dependency — use in route handlers"""
    client = aioredis.Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        db=settings.redis_db,
        password=settings.redis_password or None,
        decode_responses=True,
    )
    try:
        yield client
    finally:
        await client.aclose()


# ─── Sync Redis client (Celery workers ke liye) ─────────────────────────────
def get_sync_redis() -> sync_redis.Redis:
    return sync_redis.Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        db=settings.redis_db,
        password=settings.redis_password or None,
        decode_responses=True,
    )


# ─── Redis Stream helpers ────────────────────────────────────────────────────
class LogStream:
    """
    Redis Streams wrapper.
    
    Concept:
    - Producer (FastAPI) → XADD log_stream * field1 val1 field2 val2
    - Consumer Group → XREADGROUP reads messages, processes, XACK
    - Agar worker crash ho → unacknowledged messages dobara process hote hain
    """

    def __init__(self, redis_client: sync_redis.Redis):
        self.r = redis_client
        self.stream = settings.redis_stream_name
        self.group = settings.redis_consumer_group

    def ensure_consumer_group(self):
        """Stream aur consumer group create karo agar exist na kare"""
        try:
            self.r.xgroup_create(
                name=self.stream,
                groupname=self.group,
                id="0",          # 0 = beginning se, $ = sirf naye messages
                mkstream=True,   # stream na ho to create kar do
            )
            logger.info("Consumer group created", group=self.group)
        except Exception as e:
            if "BUSYGROUP" in str(e):
                logger.info("Consumer group already exists", group=self.group)
            else:
                raise

    def add_log(self, log_data: dict) -> str:
        """Log entry Redis Stream mein push karo — returns message ID"""
        msg_id = self.r.xadd(
            name=self.stream,
            fields=log_data,
            maxlen=100_000,   # stream size limit (old messages auto-delete)
        )
        return msg_id

    def read_logs(self, consumer_name: str, count: int = 10):
        """
        Consumer group se batch logs read karo.
        '>' matlab sirf unprocessed messages
        """
        messages = self.r.xreadgroup(
            groupname=self.group,
            consumername=consumer_name,
            streams={self.stream: ">"},
            count=count,
            block=2000,   # 2 seconds block if no messages
        )
        return messages or []

    def acknowledge(self, message_id: str):
        """Message successfully processed — acknowledge karo"""
        self.r.xack(self.stream, self.group, message_id)

    def get_pending_count(self) -> int:
        """Kitne messages pending/unprocessed hain"""
        info = self.r.xpending(self.stream, self.group)
        return info.get("pending", 0) if isinstance(info, dict) else 0
