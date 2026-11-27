import time
from collections import defaultdict, deque
import statistics
from typing import Dict, Any, Optional

class LatencyDriftDetector:
    """
    Detects abnormal performance degradation and latency anomalies
    by calculating a rolling baseline (P95 / Median) and flagging deviations.
    """

    def __init__(self, baseline_window: int = 50, anomaly_multiplier: float = 2.5, min_threshold_ms: float = 800.0):
        self.baseline_window = baseline_window
        self.anomaly_multiplier = anomaly_multiplier
        self.min_threshold_ms = min_threshold_ms
        # key: (client_id, service_endpoint) -> deque of response_time_ms
        self.history = defaultdict(lambda: deque(maxlen=baseline_window))

    def process_event(self, event: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        latency = event.get("duration_ms") or event.get("latency_ms") or event.get("response_time_ms")
        if latency is None:
            return None

        try:
            latency = float(latency)
        except (ValueError, TypeError):
            return None

        client_id = event.get("client_id", "default_client")
        endpoint = event.get("endpoint") or event.get("path") or event.get("service") or "default_service"
        key = (client_id, endpoint)

        samples = self.history[key]
        now = time.time()

        # If baseline exists, evaluate anomaly before storing
        if len(samples) >= 10:
            median_val = statistics.median(samples)
            if latency > self.min_threshold_ms and latency > (median_val * self.anomaly_multiplier):
                samples.append(latency)
                return {
                    "title": f"Critical Latency Surge on {endpoint}",
                    "severity": "HIGH",
                    "category": "Performance & Availability",
                    "client_id": client_id,
                    "source_host": event.get("host", "agent-node"),
                    "timestamp": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(now)),
                    "description": (
                        f"Response latency spiked to {latency:.1f}ms on endpoint `{endpoint}`, "
                        f"which exceeds the baseline median of {median_val:.1f}ms by {latency / max(median_val, 1):.1f}x."
                    ),
                    "remediation": "Investigate downstream database queries, CPU throttling, or memory saturation on host."
                }

        samples.append(latency)
        return None
