import os
import logging
from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from typing import Dict, Any

from app.config import UnifiedConfig
from app.api.schemas import TelemetryEvent, TelemetryBatch
from app.detectors import BruteForceDetector, LatencyDriftDetector, ErrorSpikeDetector
from app.dispatchers import AlertDispatcherRouter
from app.storage import ElasticsearchDataStreamClient, LokiClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("aetheris.engine")

# Load unified configuration from aetheris.yaml
config = UnifiedConfig()

app = FastAPI(
    title="Aetheris Engine API",
    description="Unified AI-Native Telemetry & Threat Anomaly Detection Platform",
    version="1.2.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize Notification Dispatcher from unified config
dispatcher_config = {
    "teams_webhook_url": config.teams_webhook_url,
    "slack_webhook_url": config.slack_webhook_url,
    "discord_webhook_url": config.discord_webhook_url
}
dispatcher = AlertDispatcherRouter(dispatcher_config)

# Initialize Storage Connectors (Elasticsearch Data Streams + Grafana Loki)
es_client = ElasticsearchDataStreamClient(
    endpoint=config.elasticsearch_url if config.elasticsearch_enabled else None,
    username=config.elasticsearch_auth.get("username"),
    password=config.elasticsearch_auth.get("password"),
    api_key=config.elasticsearch_auth.get("api_key"),
    verify_tls=config.elasticsearch_verify_tls
)
loki_client = LokiClient(
    endpoint=config.loki_url if config.loki_enabled else None
)

# Initialize Stateful Anomaly Detectors from unified config
bf_opts = config.brute_force_settings
brute_force_engine = BruteForceDetector(
    failure_threshold=bf_opts.get("failure_threshold", 5),
    window_seconds=bf_opts.get("window_seconds", 30)
)

lat_opts = config.latency_settings
latency_engine = LatencyDriftDetector(
    baseline_window=lat_opts.get("baseline_window", 50),
    anomaly_multiplier=lat_opts.get("anomaly_multiplier", 2.5),
    min_threshold_ms=lat_opts.get("min_threshold_ms", 500.0)
)

err_opts = config.error_spike_settings
error_spike_engine = ErrorSpikeDetector(
    error_threshold=err_opts.get("error_threshold", 4),
    window_seconds=err_opts.get("window_seconds", 20)
)

@app.get("/health", tags=["System"])
def health_check():
    return {
        "status": "online",
        "engine": "Aetheris Core v1.2.0 (Unified Config)",
        "config_file": config.config_path,
        "active_detectors": ["brute_force", "latency_drift", "error_spike"],
        "storage": {
            "elasticsearch": {
                "enabled": config.elasticsearch_enabled,
                "connected": es_client.is_connected,
                "endpoint": es_client.endpoint or "not_configured",
                "verify_tls": config.elasticsearch_verify_tls,
                "indexed_events": es_client.indexed_count,
                "buffered_events": len(es_client._queue)
            },
            "loki": {
                "enabled": config.loki_enabled,
                "endpoint": loki_client.endpoint or "not_configured",
                "pushed_events": loki_client.pushed_count,
                "buffered_events": len(loki_client._queue)
            }
        },
        "channels": {
            "teams": bool(config.teams_webhook_url),
            "slack": bool(config.slack_webhook_url),
            "discord": bool(config.discord_webhook_url)
        },
        "alerts_dispatched_count": len(dispatcher.dispatched_history)
    }

def analyze_and_dispatch(event_dict: Dict[str, Any]):
    """Unified Ingestion Pipeline: Detect -> Store -> Notify"""
    if config.elasticsearch_enabled:
        es_client.index_event(event_dict, is_alert=False)
    if config.loki_enabled:
        loki_client.push_event(event_dict)

    alerts = []
    bf_alert = brute_force_engine.process_event(event_dict)
    if bf_alert:
        alerts.append(bf_alert)

    lat_alert = latency_engine.process_event(event_dict)
    if lat_alert:
        alerts.append(lat_alert)

    err_alert = error_spike_engine.process_event(event_dict)
    if err_alert:
        alerts.append(err_alert)

    for alert in alerts:
        if config.elasticsearch_enabled:
            es_client.index_event(alert, is_alert=True)
        dispatcher.broadcast(alert)

    return alerts

@app.post("/api/v1/telemetry", tags=["Ingestion"])
def ingest_single_event(event: TelemetryEvent):
    event_dict = event.model_dump()
    alerts = analyze_and_dispatch(event_dict)
    return {
        "status": "ingested",
        "client_id": event.client_id,
        "anomalies_detected": len(alerts),
        "alerts": alerts
    }

@app.post("/api/v1/telemetry/batch", tags=["Ingestion"])
def ingest_batch_events(batch: TelemetryBatch):
    total_alerts = []
    for evt in batch.events:
        evt_dict = evt.model_dump()
        evt_dict["client_id"] = batch.client_id
        triggered = analyze_and_dispatch(evt_dict)
        total_alerts.extend(triggered)

    return {
        "status": "batch_processed",
        "events_count": len(batch.events),
        "anomalies_detected": len(total_alerts),
        "alerts": total_alerts
    }

@app.get("/api/v1/alerts/history", tags=["Audit"])
def get_alerts_history():
    return {
        "count": len(dispatcher.dispatched_history),
        "history": dispatcher.dispatched_history[-50:]
    }

@app.post("/api/v1/storage/elasticsearch/bootstrap", tags=["Storage"])
def bootstrap_es():
    success = es_client.bootstrap_cluster()
    return {
        "success": success,
        "endpoint": es_client.endpoint,
        "ilm_policy": es_client.ilm_policy_name,
        "index_template": es_client.index_template_name
    }
