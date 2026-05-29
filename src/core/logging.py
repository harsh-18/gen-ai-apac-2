import logging
import json
import sys
from datetime import datetime, timezone
from src.core.config import settings

class JSONFormatter(logging.Formatter):
    """
    Custom JSON Log formatter to seamlessly integrate with GCP Cloud Logging.
    Automatically parses fields like severity, timestamp, and exception details.
    """
    def format(self, record: logging.LogRecord) -> str:
        log_entry = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "severity": record.levelname,
            "message": record.getMessage(),
            "module": record.module,
            "filename": record.filename,
            "line_number": record.lineno,
            "environment": settings.ENV,
            "service_name": "genai-apac-api"
        }

        # Include trace context if available
        if hasattr(record, "trace_id"):
            log_entry["logging.googleapis.com/trace"] = record.trace_id
        if hasattr(record, "span_id"):
            log_entry["logging.googleapis.com/spanId"] = record.span_id

        # Aggregate exception traceback if error exists
        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)

        # Include custom metric logs (useful for APAC evaluation dashboarding)
        if hasattr(record, "latency_ms"):
            log_entry["metrics"] = {
                "latency_ms": getattr(record, "latency_ms"),
                "cache_hit": getattr(record, "cache_hit", False),
                "cache_type": getattr(record, "cache_type", None),
                "tokens_used": getattr(record, "tokens_used", 0),
                "groundedness_score": getattr(record, "groundedness_score", 1.0)
            }

        return json.dumps(log_entry)

def setup_logger() -> logging.Logger:
    logger = logging.getLogger("genai-apac")
    logger.setLevel(getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO))
    
    # Check if handlers already exist to prevent duplicate logging
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JSONFormatter())
        logger.addHandler(handler)
        
    logger.propagate = False
    return logger

logger = setup_logger()
