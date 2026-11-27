import json
import urllib.request
import urllib.error
import logging
from typing import Dict, Any

logger = logging.getLogger("aetheris.dispatchers.teams")

class TeamsDispatcher:
    """Dispatches security and anomaly alerts to Microsoft Teams via Incoming Webhooks (Adaptive Cards)."""

    def __init__(self, webhook_url: str):
        self.webhook_url = webhook_url

    def send_alert(self, alert: Dict[str, Any]) -> bool:
        if not self.webhook_url:
            logger.warning("Teams webhook URL not configured.")
            return False

        severity_colors = {
            "CRITICAL": "Attention",   # Red in AdaptiveCards
            "HIGH": "Warning",         # Orange / Yellow
            "MEDIUM": "Accent",        # Blue
            "LOW": "Good",             # Green
            "INFO": "Default"
        }
        severity = alert.get("severity", "MEDIUM").upper()
        color = severity_colors.get(severity, "Default")

        payload = {
            "type": "message",
            "attachments": [
                {
                    "contentType": "application/vnd.microsoft.card.adaptive",
                    "content": {
                        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                        "type": "AdaptiveCard",
                        "version": "1.4",
                        "body": [
                            {
                                "type": "TextBlock",
                                "text": f"🚨 [Aetheris Alert] {alert.get('title', 'Anomaly Detected')}",
                                "weight": "Bolder",
                                "size": "Large",
                                "color": color
                            },
                            {
                                "type": "FactSet",
                                "facts": [
                                    {"title": "Client ID:", "value": str(alert.get("client_id", "unknown"))},
                                    {"title": "Severity:", "value": severity},
                                    {"title": "Category:", "value": alert.get("category", "General")},
                                    {"title": "Target / Host:", "value": alert.get("source_host", "N/A")},
                                    {"title": "Timestamp:", "value": alert.get("timestamp", "N/A")}
                                ]
                            },
                            {
                                "type": "TextBlock",
                                "text": alert.get("description", "No details available."),
                                "wrap": True
                            },
                            {
                                "type": "TextBlock",
                                "text": f"**Mitigation / Action:** {alert.get('remediation', 'Investigate log stream immediately.')}",
                                "wrap": True,
                                "color": "Attention"
                            }
                        ]
                    }
                }
            ]
        }

        try:
            req = urllib.request.Request(
                self.webhook_url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status in (200, 202)
        except Exception as exc:
            logger.error(f"Failed to send alert to Teams: {exc}")
            return False
