"""
Redis Stream Consumer Worker
=============================
Yeh main background worker hai jo:
1. Redis Stream se logs padhta hai
2. ClickHouse mein batch insert karta hai
3. ML anomaly detection trigger karta hai
4. Alerts bhejta hai

Run karo: python -m app.workers.stream_processor
"""

import time
import asyncio
import signal
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from app.core.redis_client import get_sync_redis, LogStream
from app.core.clickhouse_client import insert_logs_batch
from app.ml.anomaly_detector import get_detector
from app.ml.llm_summarizer import enrich_alert_with_llm
from app.alerts.slack_alert import send_slack_alert
import structlog

logger = structlog.get_logger()

CONSUMER_NAME = "worker-1"
BATCH_SIZE = 50              # Kitne logs ek saath process kiye jaayein
FLUSH_INTERVAL_SEC = 5       # Har 5 second pe ClickHouse mein flush
DETECT_INTERVAL_SEC = 60     # Har 60 sec pe anomaly detection


class StreamProcessor:
    def __init__(self):
        self.redis = get_sync_redis()
        self.stream = LogStream(self.redis)
        self.stream.ensure_consumer_group()
        
        self.pending_logs: list[dict] = []         # ClickHouse flush buffer
        self.source_buffers: dict[str, list] = defaultdict(list)   # ML detection buffers
        
        self.last_flush = time.time()
        self.last_detect = time.time()
        self.running = True
        self.processed_count = 0
        
        # Graceful shutdown
        signal.signal(signal.SIGINT, self._shutdown)
        signal.signal(signal.SIGTERM, self._shutdown)

    def _shutdown(self, *args):
        logger.info("Shutdown signal received, flushing remaining logs...")
        self.running = False

    def process_message(self, message_id: str, fields: dict):
        """Single Redis Stream message process karo"""
        self.pending_logs.append(fields)
        
        # Source-wise buffer for ML
        source = fields.get("source", "unknown")
        self.source_buffers[source].append(fields)
        
        # Acknowledge — tell Redis we processed this
        self.stream.acknowledge(message_id)
        self.processed_count += 1

    def maybe_flush_to_clickhouse(self):
        """Periodic flush to ClickHouse"""
        now = time.time()
        should_flush = (
            len(self.pending_logs) >= BATCH_SIZE or
            (now - self.last_flush) >= FLUSH_INTERVAL_SEC
        )
        
        if should_flush and self.pending_logs:
            try:
                insert_logs_batch(self.pending_logs)
                logger.info("Flushed to ClickHouse", count=len(self.pending_logs))
                self.pending_logs.clear()
            except Exception as e:
                logger.error("ClickHouse flush failed", error=str(e))
            self.last_flush = now

    def maybe_run_detection(self):
        """Periodic ML anomaly detection"""
        now = time.time()
        if (now - self.last_detect) < DETECT_INTERVAL_SEC:
            return
        
        for source, logs in self.source_buffers.items():
            if len(logs) < 10:
                continue
            
            detector = get_detector(source)
            
            # Retrain model periodically with new data
            if len(logs) >= 50:
                detector.train(logs)
            
            # Run detection
            alerts = detector.detect_anomalies(logs)
            
            for alert in alerts:
                logger.warning("ANOMALY DETECTED", source=source, severity=alert.severity)
                
                # Async alert dispatch
                asyncio.run(self._dispatch_alert(alert))
            
            # Keep last 200 logs per source for context
            self.source_buffers[source] = logs[-200:]
        
        self.last_detect = now

    async def _dispatch_alert(self, alert):
        """LLM enrich + Slack bhejo"""
        alert = await enrich_alert_with_llm(alert)
        await send_slack_alert(alert, channel="#alerts")

    def run(self):
        logger.info("Stream processor started", consumer=CONSUMER_NAME)
        
        while self.running:
            try:
                # Redis Stream se messages padhna
                messages = self.stream.read_logs(
                    consumer_name=CONSUMER_NAME,
                    count=BATCH_SIZE,
                )
                
                if messages:
                    for stream_name, entries in messages:
                        for message_id, fields in entries:
                            self.process_message(message_id, fields)
                
                # Periodic tasks
                self.maybe_flush_to_clickhouse()
                self.maybe_run_detection()
                
                # Stats log every 100 messages
                if self.processed_count % 100 == 0 and self.processed_count > 0:
                    pending = self.stream.get_pending_count()
                    logger.info(
                        "Worker stats",
                        processed=self.processed_count,
                        pending_in_stream=pending,
                    )
                
            except KeyboardInterrupt:
                break
            except Exception as e:
                logger.error("Worker error", error=str(e))
                time.sleep(1)   # Brief pause on error
        
        # Final flush on shutdown
        if self.pending_logs:
            insert_logs_batch(self.pending_logs)
            logger.info("Final flush complete", count=len(self.pending_logs))
        
        logger.info("Stream processor stopped", total_processed=self.processed_count)


if __name__ == "__main__":
    processor = StreamProcessor()
    processor.run()
