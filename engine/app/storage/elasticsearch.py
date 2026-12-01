import os
import ssl
import json
import time
import base64
import logging
import threading
import urllib.request
import urllib.error
from typing import Dict, Any, List, Optional
from .es_templates import get_aetheris_ilm_policy, get_aetheris_index_template

logger = logging.getLogger("aetheris.storage.elasticsearch")

class ElasticsearchDataStreamClient:
    """
    Elasticsearch client with Data Stream & ILM support.
    Features:
    - Connection via URL, Basic Auth, or API Key
    - Configurable TLS verification (support for self-signed certificates, curl -k equivalent)
    - Automatic initialization of ILM policy and Composable Index Template
    - Non-blocking background worker for batch bulk indexing into Data Streams:
        * logs-aetheris.<client_id> (Telemetry logs & metrics)
        * alerts-aetheris.<client_id> (Correlated threat anomalies)
    """

    def __init__(
        self,
        endpoint: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        api_key: Optional[str] = None,
        ca_cert: Optional[str] = None,
        verify_tls: bool = False,
        ilm_policy_name: str = "aetheris-ilm-policy",
        index_template_name: str = "aetheris-telemetry-template"
    ):
        self.endpoint = (endpoint or os.getenv("ELASTICSEARCH_URL", "")).rstrip("/")
        self.username = username or os.getenv("ELASTIC_USER")
        self.password = password or os.getenv("ELASTIC_PASSWORD")
        self.api_key = api_key or os.getenv("ELASTIC_API_KEY")
        self.ca_cert = ca_cert or os.getenv("ELASTIC_CA_CERT")
        self.verify_tls = verify_tls
        self.ilm_policy_name = ilm_policy_name
        self.index_template_name = index_template_name

        # SSL context: if verify_tls is False, accept self-signed certificates (equivalent to curl -k)
        self.ssl_context = self._create_ssl_context()

        self._queue: List[Dict[str, Any]] = []
        self._lock = threading.Lock()
        self._is_running = True
        self.indexed_count = 0
        self.is_connected = False
        self.cluster_info: Dict[str, Any] = {}

        if self.endpoint:
            self._start_background_worker()
            self.bootstrap_cluster()

    def _create_ssl_context(self) -> ssl.SSLContext:
        ctx = ssl.create_default_context()
        if not self.verify_tls:
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        elif self.ca_cert and os.path.exists(self.ca_cert):
            ctx.load_verify_locations(cafile=self.ca_cert)
        return ctx

    def _build_headers(self) -> Dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "curl/8.5.0"
        }
        if self.api_key:
            headers["Authorization"] = f"ApiKey {self.api_key}"
        elif self.username and self.password:
            cred = f"{self.username}:{self.password}".encode("utf-8")
            headers["Authorization"] = f"Basic {base64.b64encode(cred).decode('utf-8')}"
        return headers

    def _request(self, method: str, path: str, payload: Optional[Any] = None) -> Optional[Dict[str, Any]]:
        if not self.endpoint:
            return None
        url = f"{self.endpoint}{path}"
        headers = self._build_headers()
        data = None
        if payload is not None:
            if isinstance(payload, str):
                data = payload.encode("utf-8")
            else:
                data = json.dumps(payload).encode("utf-8")

        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=8, context=self.ssl_context) as resp:
                body = resp.read().decode("utf-8")
                return json.loads(body) if body else {}
        except urllib.error.HTTPError as err:
            logger.warning(f"ES HTTP {err.code} on {method} {path}: {err.read().decode('utf-8', errors='ignore')}")
            return None
        except Exception as exc:
            logger.warning(f"ES Connection error on {method} {path}: {exc}")
            return None

    def bootstrap_cluster(self) -> bool:
        """Configures ILM policy and Data Stream Index Template if not already present."""
        if not self.endpoint:
            return False

        logger.info(f"Connecting to Elasticsearch at {self.endpoint}...")
        info = self._request("GET", "/")
        if not info:
            logger.warning("Elasticsearch ping failed. Ingestion will buffer in memory until cluster is up.")
            self.is_connected = False
            self.cluster_info = {}
            return False

        self.is_connected = True
        self.cluster_info = {
            "cluster_name": info.get("cluster_name", "Inconnu"),
            "version": info.get("version", {}).get("number", "N/A"),
            "tagline": info.get("tagline", "")
        }
        logger.info(f"Elasticsearch cluster connected: {info.get('cluster_name', 'default')} (v{info.get('version', {}).get('number')})")

        # 1. Put ILM Policy
        ilm_payload = get_aetheris_ilm_policy()
        ilm_res = self._request("PUT", f"/_ilm/policy/{self.ilm_policy_name}", ilm_payload)
        if ilm_res and ilm_res.get("acknowledged"):
            logger.info(f"Elasticsearch ILM policy '{self.ilm_policy_name}' verified/created.")

        # 2. Put Composable Index Template
        template_payload = get_aetheris_index_template(self.ilm_policy_name)
        tmpl_res = self._request("PUT", f"/_index_template/{self.index_template_name}", template_payload)
        if tmpl_res and tmpl_res.get("acknowledged"):
            logger.info(f"Elasticsearch Index Template '{self.index_template_name}' verified/created.")

        return True

    def index_event(self, event: Dict[str, Any], is_alert: bool = False):
        """Asynchronously queues an event or alert for Elasticsearch Data Stream bulk indexing."""
        client_id = event.get("client_id", "default").lower().replace(" ", "-")
        stream_name = f"alerts-aetheris.{client_id}" if is_alert else f"logs-aetheris.{client_id}"

        doc = dict(event)
        # Ensure standard @timestamp format
        if "@timestamp" not in doc:
            ts = doc.get("timestamp")
            if isinstance(ts, (int, float)):
                doc["@timestamp"] = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(ts))
            else:
                doc["@timestamp"] = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())

        with self._lock:
            self._queue.append({"stream": stream_name, "doc": doc})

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

        # Prepare Bulk NDJSON for Data Stream (using create op)
        lines = []
        for item in batch:
            action = {"create": {"_index": item["stream"]}}
            lines.append(json.dumps(action))
            lines.append(json.dumps(item["doc"]))
        bulk_data = "\n".join(lines) + "\n"

        headers = self._build_headers()
        headers["Content-Type"] = "application/x-ndjson"
        url = f"{self.endpoint}/_bulk"

        req = urllib.request.Request(url, data=bulk_data.encode("utf-8"), headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=8, context=self.ssl_context) as resp:
                if resp.status == 200:
                    self.indexed_count += len(batch)
                    logger.debug(f"Indexed {len(batch)} items to Elasticsearch Data Streams.")
        except Exception as exc:
            logger.warning(f"Failed to flush bulk to Elasticsearch: {exc}")
            # Re-queue batch for retry if cluster was momentarily unavailable
            with self._lock:
                if len(self._queue) < 5000:
                    self._queue.extend(batch)
