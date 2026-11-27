import json
import urllib.request
import logging
from typing import Dict, Any

logger = logging.getLogger("aetheris.dispatchers.discord")

class DiscordDispatcher:
    """Dispatches security alerts to Discord channels using Rich Embeds."""

    def __init__(self, webhook_url: str):
        self.webhook_url = webhook_url

    def send_alert(self, alert: Dict[str, Any]) -> bool:
        if not self.webhook_url:
            logger.warning("Discord webhook URL not configured.")
            return False

        # Color codes in decimal
        severity_colors = {
            "CRITICAL": 15158332, # Red
            "HIGH": 15105570,     # Orange
            "MEDIUM": 16776960,   # Yellow
            "LOW": 3066993,       # Green
            "INFO": 3447003       # Blue
        }
        severity = alert.get("severity", "MEDIUM").upper()
        color = severity_colors.get(severity, 3447003)

        payload = {
            "username": "Aetheris AI Sentinel",
            "embeds": [
                {
                    "title": f"🚨 {alert.get('title', 'Anomaly Detected')}",
                    "description": alert.get("description", "No details available."),
                    "color": color,
                    "fields": [
                        {"name": "Client", "value": str(alert.get("client_id", "N/A")), "inline": True},
                        {"name": "Severity", "value": f"`{severity}`", "inline": True},
                        {"name": "Category", "value": str(alert.get("category", "General")), "inline": True},
                        {"name": "Source Host", "value": str(alert.get("source_host", "N/A")), "inline": True},
                        {"name": "Mitigation", "value": str(alert.get("remediation", "Verify source host")), "inline": False}
                    ],
                    "footer": {"text": f"Aetheris Telemetry • {alert.get('timestamp', '')}"}
                }
            ]
        }

        try:
            req = urllib.request.Request(
                self.webhook_url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "User-Agent": "Aetheris-AlertManager/1.0"}
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status in (200, 204)
        except Exception as exc:
            logger.error(f"Failed to send alert to Discord: {exc}")
            return False
