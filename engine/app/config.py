import os
import yaml
import logging
from typing import Dict, Any, Optional

logger = logging.getLogger("aetheris.config")

DEFAULT_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "aetheris.yaml"
)

DEFAULT_ENV_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    ".env"
)

def load_dotenv(dotenv_path: str = DEFAULT_ENV_PATH):
    """Loads key=value pairs from .env into os.environ if not already present."""
    if os.path.exists(dotenv_path):
        try:
            with open(dotenv_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, val = line.split("=", 1)
                    key = key.strip()
                    val = val.strip().strip("'\"")
                    if key not in os.environ:
                        os.environ[key] = val
        except Exception as e:
            logger.warning(f"Could not load .env from {dotenv_path}: {e}")

# Load .env at module import
load_dotenv()

class UnifiedConfig:
    """Loads and provides typed access to the single unified aetheris.yaml configuration file."""

    def __init__(self, config_path: Optional[str] = None):
        self.config_path = config_path or os.getenv("AETHERIS_CONFIG_PATH", DEFAULT_CONFIG_PATH)
        self.data: Dict[str, Any] = self._load_config()

    def _load_config(self) -> Dict[str, Any]:
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    cfg = yaml.safe_load(f) or {}
                    logger.info(f"Loaded unified configuration from: {self.config_path}")
                    return cfg
            except Exception as e:
                logger.warning(f"Failed to parse {self.config_path} ({e}), falling back to defaults/env.")
        else:
            logger.info(f"Unified config file not found at {self.config_path}, using defaults/env.")
        return {}

    # Server
    @property
    def server_host(self) -> str:
        return self.data.get("server", {}).get("host") or os.getenv("SERVER_HOST", "0.0.0.0")

    @property
    def server_port(self) -> int:
        return int(self.data.get("server", {}).get("port") or os.getenv("SERVER_PORT", 8088))

    @property
    def postgres_enabled(self) -> bool:
        return self.data.get("storage", {}).get("postgres", {}).get("enabled", True)

    @property
    def postgres_url(self) -> str:
        pg_cfg = self.data.get("storage", {}).get("postgres", {})
        return os.getenv("POSTGRES_URL") or os.getenv("DATABASE_URL") or pg_cfg.get("url", "")

    # Elasticsearch
    @property
    def elasticsearch_enabled(self) -> bool:
        return self.data.get("storage", {}).get("elasticsearch", {}).get("enabled", True)

    @property
    def elasticsearch_url(self) -> str:
        es_cfg = self.data.get("storage", {}).get("elasticsearch", {})
        return os.getenv("ELASTICSEARCH_URL") or (es_cfg.get("url") if es_cfg.get("enabled", True) else "")

    @property
    def elasticsearch_user(self) -> str:
        return os.getenv("ELASTIC_USER") or self.data.get("storage", {}).get("elasticsearch", {}).get("auth", {}).get("username", "")

    @property
    def elasticsearch_password(self) -> str:
        return os.getenv("ELASTIC_PASSWORD") or self.data.get("storage", {}).get("elasticsearch", {}).get("auth", {}).get("password", "")

    @property
    def elasticsearch_api_key(self) -> str:
        return os.getenv("ELASTIC_API_KEY") or self.data.get("storage", {}).get("elasticsearch", {}).get("auth", {}).get("api_key", "")

    @property
    def elasticsearch_verify_tls(self) -> bool:
        """Whether to verify TLS certificates (False = ignore self-signed certs, like curl -k)."""
        env_val = os.getenv("ELASTIC_VERIFY_TLS")
        if env_val is not None:
            return env_val.lower() in ("true", "1", "yes")
        return bool(self.data.get("storage", {}).get("elasticsearch", {}).get("verify_tls", False))

    # Loki
    @property
    def loki_enabled(self) -> bool:
        return self.data.get("storage", {}).get("loki", {}).get("enabled", True)

    @property
    def loki_url(self) -> str:
        loki_cfg = self.data.get("storage", {}).get("loki", {})
        return os.getenv("LOKI_URL") or (loki_cfg.get("url") if loki_cfg.get("enabled", True) else "")

    # Channels / Webhooks
    @property
    def teams_webhook_url(self) -> str:
        teams_cfg = self.data.get("channels", {}).get("teams", {})
        if teams_cfg.get("enabled", True):
            return os.getenv("TEAMS_WEBHOOK_URL") or teams_cfg.get("webhook_url", "")
        return ""

    @property
    def slack_webhook_url(self) -> str:
        slack_cfg = self.data.get("channels", {}).get("slack", {})
        if slack_cfg.get("enabled", True):
            return os.getenv("SLACK_WEBHOOK_URL") or slack_cfg.get("webhook_url", "")
        return ""

    @property
    def discord_webhook_url(self) -> str:
        discord_cfg = self.data.get("channels", {}).get("discord", {})
        if discord_cfg.get("enabled", True):
            return os.getenv("DISCORD_WEBHOOK_URL") or discord_cfg.get("webhook_url", "")
        return ""

    # Detectors
    @property
    def brute_force_settings(self) -> Dict[str, Any]:
        return self.data.get("detectors", {}).get("brute_force", {"failure_threshold": 5, "window_seconds": 30})

    @property
    def latency_settings(self) -> Dict[str, Any]:
        return self.data.get("detectors", {}).get("latency_drift", {"baseline_window": 50, "anomaly_multiplier": 2.5, "min_threshold_ms": 500.0})

    @property
    def error_spike_settings(self) -> Dict[str, Any]:
        return self.data.get("detectors", {}).get("error_spike", {"error_threshold": 4, "window_seconds": 20})
