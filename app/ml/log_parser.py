import re
import numpy as np
from datetime import datetime
from typing import Optional
import structlog

logger = structlog.get_logger()

# Common log patterns (regex)
LOG_PATTERNS = {
    "nginx_access": re.compile(
        r'(?P<ip>\S+) \S+ \S+ \[(?P<time>[^\]]+)\] '
        r'"(?P<method>\S+) (?P<path>\S+) \S+" '
        r'(?P<status>\d{3}) (?P<bytes>\d+)'
    ),
    "python_exception": re.compile(
        r'(?P<error_type>\w+Error|\w+Exception): (?P<message>.+)'
    ),
    "response_time": re.compile(
        r'(?:took|elapsed|duration|time)[=:\s]+(?P<ms>[\d.]+)\s*(?:ms|milliseconds)?',
        re.IGNORECASE
    ),
}

# Level → numeric score (ML ke liye)
LEVEL_SCORES = {
    "DEBUG": 0,
    "INFO": 1,
    "WARNING": 2,
    "ERROR": 3,
    "CRITICAL": 4,
}


def extract_features(log: dict) -> np.ndarray:
    """
    Log dictionary ko ML-ready numeric feature vector mein convert karo.
    
    Features:
    [0] level_score       — DEBUG=0 ... CRITICAL=4
    [1] message_length    — log message ki length
    [2] has_error_keyword — ERROR/exception keywords present?
    [3] has_stack_trace   — traceback present?
    [4] status_code_bucket— HTTP 2xx=0, 3xx=1, 4xx=2, 5xx=3
    [5] response_time_ms  — response time (0 if not present)
    [6] hour_of_day       — 0-23 (night anomalies alag hote hain)
    [7] is_weekend        — 0 or 1
    """
    message = log.get("message", "")
    level = log.get("level", "INFO")
    
    # Feature 0: Level numeric
    level_score = LEVEL_SCORES.get(level, 1)
    
    # Feature 1: Message length (normalized)
    msg_length = min(len(message) / 1000.0, 1.0)
    
    # Feature 2: Error keywords
    error_keywords = ["error", "exception", "failed", "failure", "crash", "fatal", "panic"]
    has_error = float(any(kw in message.lower() for kw in error_keywords))
    
    # Feature 3: Stack trace
    has_trace = float("traceback" in message.lower() or "at line" in message.lower())
    
    # Feature 4: HTTP status code
    status = log.get("status_code")
    if status:
        status = int(status) if isinstance(status, str) and status.isdigit() else status
        if isinstance(status, int):
            if 200 <= status < 300: status_bucket = 0
            elif 300 <= status < 400: status_bucket = 1
            elif 400 <= status < 500: status_bucket = 2
            else: status_bucket = 3  # 5xx = bad
        else:
            status_bucket = 0
    else:
        status_bucket = 0
    
    # Feature 5: Response time
    rt = log.get("response_time_ms", "")
    try:
        rt_val = min(float(rt) / 10000.0, 1.0) if rt else 0.0  # normalize to 10s max
    except (ValueError, TypeError):
        rt_val = 0.0
    
    # Feature 6 & 7: Temporal features
    ts_str = log.get("timestamp", "")
    try:
        ts = datetime.fromisoformat(ts_str) if ts_str else datetime.utcnow()
        hour = ts.hour / 23.0
        is_weekend = float(ts.weekday() >= 5)
    except Exception:
        hour = 0.5
        is_weekend = 0.0
    
    return np.array([
        level_score / 4.0,    # normalize 0-1
        msg_length,
        has_error,
        has_trace,
        status_bucket / 3.0,  # normalize 0-1
        rt_val,
        hour,
        is_weekend,
    ], dtype=np.float32)


def extract_error_type(message: str) -> Optional[str]:
    """Python exceptions aur error types extract karo"""
    match = LOG_PATTERNS["python_exception"].search(message)
    if match:
        return match.group("error_type")
    
    # Generic patterns
    if "timeout" in message.lower(): return "TimeoutError"
    if "connection refused" in message.lower(): return "ConnectionError"
    if "out of memory" in message.lower(): return "MemoryError"
    if "disk full" in message.lower(): return "DiskError"
    return None
