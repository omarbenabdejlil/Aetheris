import logging
from typing import Dict, Any, List
from .teams import TeamsDispatcher
from .slack import SlackDispatcher
from .discord import DiscordDispatcher

logger = logging.getLogger("aetheris.dispatchers.router")

class AlertDispatcherRouter:
    """Routes alerts to configured customer channels according to their settings."""

    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}
        self.dispatchers = []
        self._init_dispatchers()
        self.dispatched_history: List[Dict[str, Any]] = []

    def _init_dispatchers(self):
        teams_url = self.config.get("teams_webhook_url")
        if teams_url:
            self.dispatchers.append(("Teams", TeamsDispatcher(teams_url)))

        slack_url = self.config.get("slack_webhook_url")
        if slack_url:
            self.dispatchers.append(("Slack", SlackDispatcher(slack_url)))

        discord_url = self.config.get("discord_webhook_url")
        if discord_url:
            self.dispatchers.append(("Discord", DiscordDispatcher(discord_url)))

    def broadcast(self, alert: Dict[str, Any]) -> Dict[str, bool]:
        """Broadcasts an alert across all active notification channels."""
        results = {}
        self.dispatched_history.append(alert)
        logger.info(f"Broadcasting alert: [{alert.get('severity')}] {alert.get('title')}")

        if not self.dispatchers:
            logger.info("No external webhooks configured; alert recorded locally for demo.")
            return {"local_demo": True}

        for name, dispatcher in self.dispatchers:
            success = dispatcher.send_alert(alert)
            results[name] = success
            logger.info(f"Alert sent to {name}: success={success}")

        return results
