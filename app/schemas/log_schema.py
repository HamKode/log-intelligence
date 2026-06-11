from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime
import uuid


class LogEntry(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    source: str                          # e.g. "payment-service", "auth-service"
    level: str = "INFO"                  # DEBUG, INFO, WARNING, ERROR, CRITICAL
    message: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    host: str = "unknown"
    environment: str = "production"
    request_id: str = ""
    user_id: str = ""
    status_code: Optional[int] = None
    response_time_ms: Optional[float] = None
    error_type: Optional[str] = None

    def to_redis_dict(self) -> dict:
        """Redis Stream mein store karne ke liye flat dict"""
        return {
            "id": self.id,
            "source": self.source,
            "level": self.level,
            "message": self.message,
            "timestamp": self.timestamp.isoformat(),
            "host": self.host,
            "environment": self.environment,
            "request_id": self.request_id,
            "user_id": self.user_id,
            "status_code": str(self.status_code) if self.status_code else "",
            "response_time_ms": str(self.response_time_ms) if self.response_time_ms else "",
            "error_type": self.error_type or "",
        }


class BulkLogRequest(BaseModel):
    api_key: str
    logs: list[LogEntry] = Field(..., max_length=1000)


class LogQueryResponse(BaseModel):
    logs: list[dict]
    total: int
    limit: int
    offset: int


class LogQueryParams(BaseModel):
    source: Optional[str] = None
    level: Optional[str] = None
    search: Optional[str] = None
    limit: int = 100
    offset: int = 0
