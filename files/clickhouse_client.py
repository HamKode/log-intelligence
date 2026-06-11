from clickhouse_driver import Client
from app.core.config import settings
import structlog

logger = structlog.get_logger()


def get_clickhouse() -> Client:
    return Client(
        host=settings.clickhouse_host,
        port=settings.clickhouse_port,
        database=settings.clickhouse_db,
        user=settings.clickhouse_user,
        password=settings.clickhouse_password,
    )


def init_clickhouse_tables():
    """
    ClickHouse tables create karo.
    
    ClickHouse kyun use kar rahe hain?
    - Log data billions of rows tak ja sakta hai
    - ClickHouse columnar storage hai — time-range queries bahut fast hain
    - MergeTree engine background mein data sort/compress karta hai
    """
    client = get_clickhouse()
    
    # Main logs table
    client.execute("""
        CREATE TABLE IF NOT EXISTS logs (
            id          String,
            source      LowCardinality(String),   -- LowCardinality = enum-like, fast group by
            level       LowCardinality(String),
            message     String,
            timestamp   DateTime64(3),             -- millisecond precision
            host        LowCardinality(String),
            environment LowCardinality(String),
            request_id  String,
            user_id     String,
            status_code Nullable(Int32),
            response_time_ms Nullable(Float64),
            error_type  LowCardinality(String),
            ingested_at DateTime DEFAULT now()
        )
        ENGINE = MergeTree()
        PARTITION BY toYYYYMM(timestamp)           -- monthly partitions
        ORDER BY (source, timestamp)               -- primary sort key
        TTL timestamp + INTERVAL 90 DAY            -- 90 din baad auto-delete
        SETTINGS index_granularity = 8192
    """)
    
    # Anomaly alerts table
    client.execute("""
        CREATE TABLE IF NOT EXISTS anomaly_alerts (
            alert_id    String,
            source      String,
            severity    LowCardinality(String),
            anomaly_score Float64,
            log_count   UInt32,
            summary     String,
            detected_at DateTime DEFAULT now()
        )
        ENGINE = MergeTree()
        ORDER BY (source, detected_at)
        TTL detected_at + INTERVAL 365 DAY
    """)
    
    logger.info("ClickHouse tables initialized")


def insert_logs_batch(logs: list[dict]):
    """
    Batch insert — ClickHouse ke liye optimal approach.
    Ek-ek insert KABHI mat karo — always batch mein karo.
    """
    if not logs:
        return
    
    client = get_clickhouse()
    
    columns = [
        "id", "source", "level", "message", "timestamp",
        "host", "environment", "request_id", "user_id",
        "status_code", "response_time_ms", "error_type"
    ]
    
    rows = []
    for log in logs:
        rows.append((
            log.get("id", ""),
            log.get("source", ""),
            log.get("level", "INFO"),
            log.get("message", ""),
            log.get("timestamp", ""),
            log.get("host", ""),
            log.get("environment", "production"),
            log.get("request_id", ""),
            log.get("user_id", ""),
            int(log["status_code"]) if log.get("status_code") else None,
            float(log["response_time_ms"]) if log.get("response_time_ms") else None,
            log.get("error_type", ""),
        ))
    
    client.execute(
        f"INSERT INTO logs ({', '.join(columns)}) VALUES",
        rows
    )
    logger.info("Batch inserted to ClickHouse", count=len(rows))


def query_logs(
    source: str = None,
    level: str = None,
    start_time: str = None,
    end_time: str = None,
    search: str = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict]:
    client = get_clickhouse()
    
    where_clauses = []
    params = {}
    
    if source:
        where_clauses.append("source = %(source)s")
        params["source"] = source
    if level:
        where_clauses.append("level = %(level)s")
        params["level"] = level
    if start_time:
        where_clauses.append("timestamp >= %(start_time)s")
        params["start_time"] = start_time
    if end_time:
        where_clauses.append("timestamp <= %(end_time)s")
        params["end_time"] = end_time
    if search:
        where_clauses.append("positionCaseInsensitive(message, %(search)s) > 0")
        params["search"] = search
    
    where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
    
    query = f"""
        SELECT id, source, level, message, timestamp, host, 
               status_code, response_time_ms, error_type
        FROM logs
        {where_sql}
        ORDER BY timestamp DESC
        LIMIT %(limit)s OFFSET %(offset)s
    """
    params["limit"] = limit
    params["offset"] = offset
    
    results = client.execute(query, params, with_column_types=True)
    rows, columns = results
    col_names = [col[0] for col in columns]
    
    return [dict(zip(col_names, row)) for row in rows]
