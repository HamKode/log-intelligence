from pydantic import BaseModel
from typing import Literal, Optional
from datetime import datetime

AlertSeverity = Literal["low", "medium", "high", "critical"]


class AnomalyAlert(BaseModel):
    alert_id: str
    source: str
    severity: AlertSeverity
    anomaly_score: float             # 0.0 - 1.0
    sample_messages: list[str] = []
    log_count: int
    time_window_minutes: int = 5
    detected_at: datetime
    summary: Optional[str] = None           # LLM se aata hai
    suggested_action: Optional[str] = None  # LLM se aata hai
