CREATE DATABASE IF NOT EXISTS log_intelligence;

CREATE TABLE IF NOT EXISTS log_intelligence.logs (
    id          String,
    source      LowCardinality(String),
    level       LowCardinality(String),
    message     String,
    timestamp   DateTime64(3),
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
PARTITION BY toYYYYMM(timestamp)
ORDER BY (source, timestamp)
TTL timestamp + INTERVAL 90 DAY
SETTINGS index_granularity = 8192;

CREATE TABLE IF NOT EXISTS log_intelligence.anomaly_alerts (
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
TTL detected_at + INTERVAL 365 DAY;
