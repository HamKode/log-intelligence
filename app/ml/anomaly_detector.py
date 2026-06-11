import numpy as np
import pickle
import os
from datetime import datetime
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from app.ml.log_parser import extract_features
from app.core.config import settings
from app.schemas.alert_schema import AnomalyAlert, AlertSeverity
import structlog
import uuid

logger = structlog.get_logger()

MODEL_PATH = "/tmp/anomaly_models"
os.makedirs(MODEL_PATH, exist_ok=True)


class LogAnomalyDetector:
    """
    Isolation Forest se log anomalies detect karo.
    
    Isolation Forest kaise kaam karta hai:
    - Normal data points ko isolate karna mushkil hota hai (zyada splits chahiye)
    - Anomalous points akele hote hain — jaldi isolate ho jaate hain
    - Score: -1 = anomaly, 1 = normal
    
    Har service (source) ka apna model hota hai — taake
    payment-service aur auth-service ke patterns alag rahen.
    """

    def __init__(self, source: str):
        self.source = source
        self.model: IsolationForest | None = None
        self.scaler: StandardScaler | None = None
        self.is_trained = False
        self.training_count = 0
        self.model_file = os.path.join(MODEL_PATH, f"{source}_model.pkl")
        
        # Load existing model if available
        self._load_model()

    def _load_model(self):
        if os.path.exists(self.model_file):
            try:
                with open(self.model_file, "rb") as f:
                    data = pickle.load(f)
                    self.model = data["model"]
                    self.scaler = data["scaler"]
                    self.training_count = data["training_count"]
                    self.is_trained = True
                logger.info("Model loaded from disk", source=self.source)
            except Exception as e:
                logger.warning("Could not load model", error=str(e))

    def _save_model(self):
        with open(self.model_file, "wb") as f:
            pickle.dump({
                "model": self.model,
                "scaler": self.scaler,
                "training_count": self.training_count,
            }, f)

    def train(self, logs: list[dict]):
        """
        Logs ka batch dekh ke model train/retrain karo.
        Minimum 50 logs chahiye ek meaningful model ke liye.
        """
        if len(logs) < 50:
            logger.info("Not enough logs to train", count=len(logs), needed=50)
            return False
        
        # Feature matrix banao
        X = np.array([extract_features(log) for log in logs])
        
        # Scale features
        self.scaler = StandardScaler()
        X_scaled = self.scaler.fit_transform(X)
        
        # Train Isolation Forest
        self.model = IsolationForest(
            contamination=settings.anomaly_contamination,  # expected anomaly %
            n_estimators=100,
            random_state=42,
            n_jobs=-1,   # use all CPU cores
        )
        self.model.fit(X_scaled)
        
        self.is_trained = True
        self.training_count += len(logs)
        self._save_model()
        
        logger.info("Model trained", source=self.source, samples=len(logs))
        return True

    def score_logs(self, logs: list[dict]) -> list[float]:
        """
        Har log ka anomaly score return karo (0.0 - 1.0).
        1.0 = definitely anomalous, 0.0 = normal
        """
        if not self.is_trained or len(logs) == 0:
            return [0.0] * len(logs)
        
        X = np.array([extract_features(log) for log in logs])
        X_scaled = self.scaler.transform(X)
        
        # Isolation Forest scores: -1 to 1 (negative = anomaly)
        raw_scores = self.model.score_samples(X_scaled)  # decision function
        
        # Convert to 0-1 range where 1 = most anomalous
        # score_samples returns negative scores, more negative = more anomalous
        min_score = raw_scores.min()
        max_score = raw_scores.max()
        if max_score == min_score:
            return [0.0] * len(logs)
        
        normalized = (raw_scores - min_score) / (max_score - min_score)
        return (1.0 - normalized).tolist()  # flip: high = anomalous

    def detect_anomalies(self, logs: list[dict]) -> list[AnomalyAlert]:
        """
        Logs analyze karo aur alerts generate karo.
        Returns list of AnomalyAlert objects.
        """
        if not self.is_trained:
            logger.info("Model not trained yet, skipping detection", source=self.source)
            return []
        
        scores = self.score_logs(logs)
        threshold = settings.alert_threshold
        
        # Anomalous logs filter karo
        anomalous = [
            (log, score) for log, score in zip(logs, scores)
            if score >= threshold
        ]
        
        if not anomalous:
            return []
        
        # Severity determine karo
        avg_score = sum(s for _, s in anomalous) / len(anomalous)
        severity = self._score_to_severity(avg_score)
        
        # Sample messages collect karo
        sample_messages = [log.get("message", "")[:200] for log, _ in anomalous[:5]]
        
        alert = AnomalyAlert(
            alert_id=str(uuid.uuid4()),
            source=self.source,
            severity=severity,
            anomaly_score=round(avg_score, 4),
            sample_messages=sample_messages,
            log_count=len(anomalous),
            time_window_minutes=5,
            detected_at=datetime.utcnow(),
        )
        
        logger.warning(
            "Anomaly detected",
            source=self.source,
            severity=severity,
            count=len(anomalous),
            score=avg_score,
        )
        return [alert]

    def _score_to_severity(self, score: float) -> AlertSeverity:
        if score >= 0.9: return "critical"
        if score >= 0.8: return "high"
        if score >= 0.7: return "medium"
        return "low"


# ─── Global registry of detectors (one per source) ──────────────────────────
_detectors: dict[str, LogAnomalyDetector] = {}

def get_detector(source: str) -> LogAnomalyDetector:
    if source not in _detectors:
        _detectors[source] = LogAnomalyDetector(source)
    return _detectors[source]
