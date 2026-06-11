from pydantic_settings import BaseSettings
from pydantic import Field
from functools import lru_cache


class Settings(BaseSettings):
    # App
    app_name: str = "Log Intelligence SaaS"
    app_env: str = "development"
    debug: bool = True
    secret_key: str = "change-me-in-production"

    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0
    redis_password: str = ""
    redis_stream_name: str = "log_stream"
    redis_consumer_group: str = "log_processors"

    # ClickHouse
    clickhouse_host: str = "localhost"
    clickhouse_port: int = 9000
    clickhouse_db: str = "log_intelligence"
    clickhouse_user: str = "default"
    clickhouse_password: str = ""

    # PostgreSQL
    database_url: str = "postgresql+asyncpg://postgres:password@localhost:5432/log_intelligence"

    # OpenAI
    openai_api_key: str = ""
    openai_model: str = "gpt-4o"

    # Alerts
    slack_bot_token: str = ""
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""

    # ML settings
    anomaly_contamination: float = 0.05   # 5% data anomaly expected
    anomaly_window_size: int = 100         # logs per training window
    alert_threshold: float = 0.7           # anomaly score to trigger alert

    class Config:
        env_file = ".env"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
