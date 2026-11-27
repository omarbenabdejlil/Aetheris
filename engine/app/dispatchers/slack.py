import json
import urllib.request
import logging
from typing import Dict, Any

logger = logging.getLogger("aetheris.dispatchers.slack")

class SlackDispatcher:
    """Dispatches security alerts to Slack using Block Kit format."""

    def __init__(self, webhook_url: str):
        self.webhook_url = webhook_url

    def send_alert(self, alert: Dict[str, Any]) -> bool:
        if not self.webhook_url:
            logger.warning("Slack webhook URL not configured.")
            return False

        severity_icons = {
            "CRITICAL": "🔴",
            "HIGH": "🟠",
            "MEDIUM": "🟡",
            "LOW": "🟢",
            "INFO": "ℹ️"
        }
        severity = alert.get("severity", "MEDIUM").upper()
        icon = severity_icons.get(severity, "⚠️")

        payload = {
            "blocks": [
                {
                    "type": "header",
                    "text": {
                        "type": "plain_text",
                        "text": f"{icon} Aetheris Alert: {alert.get('title', 'Anomaly Detected')}",
                        "emoji": True
                    }
                },
                {
                    "type": "section",
                    "fields": [
                        {"type": "mrkdwn", "text": f"*Client:* {alert.get('client_id', 'unknown')}"},
                        {"type": "mrkdwn", "text": f"*Severity:* `{severity}`"},
                        {"type": "mrkdwn", "text": f"*Category:* {alert.get('category', 'Threat')}"},
                        {"type": "mrkdwn", "text": f"*Host:* `{alert.get('source_host', 'N/A')}`"}
                    ]
                },
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"*Description:*\n{alert.get('description', 'N/A')}"
                    }
                },
                {
                    "type": "context",
                    "elements": [
                        {
                            "type": "mrkdwn",
                            "text": f"💡 *Remediation:* {alert.get('remediation', 'Inspect telemetry.')} | *Time:* {alert.get('timestamp', 'now')}"
                        }
                    ]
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
                return resp.status == 200
        except Exception as exc:
            logger.error(f"Failed to send alert to Slack: {exc}")
            return False
