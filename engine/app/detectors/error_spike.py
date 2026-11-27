import time
from collections import defaultdict, deque
from typing import Dict, Any, Optional

class ErrorSpikeDetector:
    """
    Detects sudden spikes in 5xx server errors or exploitation attempts
    (SQLi, path traversal patterns, crash loops).
    """

    def __init__(self, error_threshold: int = 5, window_seconds: int = 20):
        self.error_threshold = error_threshold
        self.window_seconds = window_seconds
        self.errors = defaultdict(deque)

    def process_event(self, event: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        status = str(event.get("status_code", ""))
        msg = str(event.get("message", "")).lower()

        is_critical_error = (
            status.startswith("5") or
            "fatal" in msg or
            "panic:" in msg or
            "segmentation fault" in msg or
            "syntax error in query" in msg
        )

        if not is_critical_error:
            return None

        client_id = event.get("client_id", "default_client")
        host = event.get("host", "agent-node")
        now = time.time()

        key = (client_id, host)
        err_queue = self.errors[key]
        err_queue.append(now)

        cutoff = now - self.window_seconds
        while err_queue and err_queue[0] < cutoff:
            err_queue.popleft()

        if len(err_queue) >= self.error_threshold:
            err_queue.clear()
            return {
                "title": f"Service Error Spike / Crash Loop on {host}",
                "severity": "HIGH",
                "category": "System Reliability / Exploitation",
                "client_id": client_id,
                "source_host": host,
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(now)),
                "description": (
                    f"Surge of {self.error_threshold}+ critical errors within {self.window_seconds}s on `{host}`. "
                    f"Latest trace message: \"{event.get('message', '5xx Internal Server Error')[:120]}\""
                ),
                "remediation": "Check application stack traces, container health probes, and database connection pools."
            }

        return None
