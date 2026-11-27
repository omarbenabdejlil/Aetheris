import time
from collections import defaultdict, deque
from typing import Dict, Any, Optional

class BruteForceDetector:
    """
    Detects abnormal authentication failures (SSH, Web logins, API keys)
    using a sliding time-window token bucket per source IP.
    """

    def __init__(self, failure_threshold: int = 5, window_seconds: int = 30):
        self.failure_threshold = failure_threshold
        self.window_seconds = window_seconds
        # key: (client_id, source_ip) -> deque of failure timestamps
        self.tracker = defaultdict(deque)

    def process_event(self, event: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        # Look for authentication failure signals
        log_line = str(event.get("message", "")).lower()
        status_code = str(event.get("status_code", ""))
        action = str(event.get("action", "")).lower()

        is_auth_failure = (
            "failed password" in log_line or
            "authentication failure" in log_line or
            "invalid user" in log_line or
            status_code in ("401", "403") or
            "login_failed" in action
        )

        if not is_auth_failure:
            return None

        client_id = event.get("client_id", "default_client")
        source_ip = event.get("source_ip") or event.get("ip") or "unknown_ip"
        target_account = event.get("target_user") or event.get("user") or "unknown_user"
        now = event.get("timestamp") or time.time()
        if isinstance(now, str):
            now = time.time()

        key = (client_id, source_ip)
        failures = self.tracker[key]
        failures.append(now)

        # Evict timestamps older than sliding window
        cutoff = now - self.window_seconds
        while failures and failures[0] < cutoff:
            failures.popleft()

        # Check threshold
        if len(failures) >= self.failure_threshold:
            # Clear window to prevent continuous alert storm for same spike
            failures.clear()
            return {
                "title": f"Brute Force / Auth Storm Detected from {source_ip}",
                "severity": "CRITICAL",
                "category": "Threat / Credential Access",
                "client_id": client_id,
                "source_host": event.get("host", "agent-node"),
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(now)),
                "description": (
                    f"Identified {self.failure_threshold}+ consecutive authentication failures within "
                    f"{self.window_seconds}s window from origin IP: `{source_ip}` targeting account: `{target_account}`."
                ),
                "remediation": f"Blacklist IP `{source_ip}` at edge firewall / cloud security group and enforce MFA on `{target_account}`."
            }

        return None
