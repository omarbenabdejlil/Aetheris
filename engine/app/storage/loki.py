import os
import json
import time
import base64
import logging
import threading
import urllib.request
import urllib.error
from typing import Dict, Any, List, Optional

logger = logging.getLogger("aetheris.storage.loki")

class LokiClient:
    """
    Grafana Loki push API connector.
    Transmits log streams to Loki using `/loki/api/v1/push`.
    Labels indexed: client_id, host, level, category.
    """

    def __init__(
        self,
        endpoint: Optional[str] = None,
        tenant_id: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None
    ):
        self.endpoint = (endpoint or os.getenv("LOKI_URL", "")).rstrip("/")
        self.tenant_id = tenant_id or os.getenv("LOKI_TENANT_ID")
        self.username = username or os.getenv("LOKI_USER")
        self.password = password or os.getenv("LOKI_PASSWORD")

        self._queue: List[Dict[str, Any]] = []
        self._lock = threading.Lock()
        self._is_running = True
        self.pushed_count = 0

        if self.endpoint:
            self._start_background_worker()

    def _build_headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.tenant_id:
            headers["X-Scope-OrgID"] = self.tenant_id
        if self.username and self.password:
            cred = f"{self.username}:{self.password}".encode("utf-8")
            headers["Authorization"] = f"Basic {base64.b64encode(cred).decode('utf-8')}"
        return headers

    def push_event(self, event: Dict[str, Any]):
        """Queues an event for Loki stream ingestion."""
        if not self.endpoint:
            return

        with self._lock:
            self._queue.append(event)

    def _start_background_worker(self):
        worker = threading.Thread(target=self._flush_loop, daemon=True)
        worker.start()

    def _flush_loop(self):
        while self._is_running:
            time.sleep(2.0)
            self.flush()

    def flush(self):
        with self._lock:
            if not self._queue:
                return
            batch = self._queue[:]
            self._queue.clear()

        if not self.endpoint:
            return

        # Format Loki payload:
        # streams: [{ stream: { labels... }, values: [ [ "<nanosecond_ts>", "<log line>" ] ] }]
        streams_map = {}
        for evt in batch:
            client_id = str(evt.get("client_id", "default"))
            host = str(evt.get("host", "agent-node"))
            level = str(evt.get("level", "INFO"))
            label_key = (client_id, host, level)

            ts_sec = evt.get("timestamp") or time.time()
            if isinstance(ts_sec, str):
                ts_sec = time.time()
            ts_nano = str(int(float(ts_sec) * 1_000_000_000))

            log_entry = json.dumps(evt)
            if label_key not in streams_map:
                streams_map[label_key] = []
            streams_map[label_key].append([ts_nano, log_entry])

        payload = {
            "streams": [
                {
                    "stream": {
                        "job": "aetheris-telemetry",
                        "client_id": k[0],
                        "host": k[1],
                        "level": k[2]
                    },
                    "values": v
                }
                for k, v in streams_map.items()
            ]
        }

        url = f"{self.endpoint}/loki/api/v1/push"
        headers = self._build_headers()
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                if resp.status in (200, 204):
                    self.pushed_count += len(batch)
                    logger.debug(f"Pushed {len(batch)} logs to Loki.")
        except Exception as exc:
            logger.warning(f"Failed to push logs to Loki: {exc}")
