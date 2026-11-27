import time
import os
import sys
import json
import socket
import logging
from typing import Optional

logging.basicConfig(level=logging.INFO, format="%(asctime)s [Aetheris Agent] %(message)s")
logger = logging.getLogger("agent")

class PythonTelemetryAgent:
    """Portable cross-platform agent collector for demonstration."""

    def __init__(self, client_id: str, endpoint: str):
        self.client_id = client_id
        self.endpoint = endpoint
        self.hostname = socket.gethostname()

    def send_event(self, **kwargs):
        import urllib.request
        payload = {
            "client_id": self.client_id,
            "host": self.hostname,
            "timestamp": time.time(),
            **kwargs
        }

        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self.endpoint}/api/v1/telemetry",
            data=data,
            headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(req, timeout=3) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                if result.get("anomalies_detected", 0) > 0:
                    logger.warning(f"⚠️ ANOMALY TRIGGERED ON CORE: {result.get('alerts')}")
                return result
        except Exception as err:
            logger.error(f"Failed to transmit telemetry to {self.endpoint}: {err}")
            return None
