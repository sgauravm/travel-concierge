# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Structured JSON Logging utility matching Phase 2 requirements."""

import json
import logging
import sys
from datetime import UTC, datetime

from opentelemetry import trace


class StructuredJsonFormatter(logging.Formatter):
    """Custom JSON formatter to output structured logs with OpenTelemetry tracing."""

    def format(self, record: logging.LogRecord) -> str:
        # Resolve active OpenTelemetry trace ID
        span = trace.get_current_span()
        trace_id = "N/A"
        if span and span.get_span_context().is_valid:
            trace_id = f"{span.get_span_context().trace_id:032x}"

        # Standard structured metadata
        log_data = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "trace_id": trace_id,
        }

        # Extract message content
        if isinstance(record.msg, dict):
            # If the user logs a dictionary directly, merge it
            log_data.update(record.msg)
            # Ensure "message" is populated if not explicitly in dict
            if "message" not in log_data:
                log_data["message"] = record.msg.get("event") or "structured_event"
        else:
            log_data["message"] = record.getMessage()

        # Merge extra attributes if passed via extra={}
        if hasattr(record, "extra_attrs") and isinstance(record.extra_attrs, dict):
            for extra_key, extra_val in record.extra_attrs.items():
                log_data[extra_key] = extra_val

        return json.dumps(log_data)


def get_json_logger(name: str) -> logging.Logger:
    """Configures and returns a structured JSON logger.

    Args:
        name: Name of the logger (typically __name__).

    Returns:
        A logging.Logger configured with the StructuredJsonFormatter.
    """
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)

    # Avoid adding duplicate handlers if already configured
    if not logger.handlers:
        # 1. Standard Console stdout handler
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(StructuredJsonFormatter())
        logger.addHandler(handler)

        # 2. Google Cloud Logging handler for direct cloud streaming (only if telemetry is enabled)
        import os

        if os.environ.get(
            "GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY", "false"
        ).lower() in ("true", "1"):
            try:
                from google.cloud import logging as google_cloud_logging
                from google.cloud.logging.handlers import CloudLoggingHandler

                client = google_cloud_logging.Client()
                gcp_handler = CloudLoggingHandler(client, name=name)
                gcp_handler.setFormatter(StructuredJsonFormatter())
                logger.addHandler(gcp_handler)
            except Exception:
                # Fall back gracefully if credentials or GCP context is missing
                pass

        # Avoid double logging in default parent console loggers
        logger.propagate = False

    return logger
