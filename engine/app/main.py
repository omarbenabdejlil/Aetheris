import os
import logging
from fastapi import FastAPI, HTTPException, Request, Form, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from typing import Dict, Any, List, Optional

from app.config import UnifiedConfig
from app.api.schemas import TelemetryEvent, TelemetryBatch
from app.detectors import BruteForceDetector, LatencyDriftDetector, ErrorSpikeDetector
from app.dispatchers import AlertDispatcherRouter
from app.storage import ElasticsearchDataStreamClient, LokiClient
from app.auth import (
    AdmissionDatabase,
    AetherisLicenseEngine,
    create_session_token,
    verify_session_token
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("aetheris.engine")

# Load unified configuration from aetheris.yaml & .env
config = UnifiedConfig()

app = FastAPI(
    title="Aetheris Engine API",
    description="Unified AI-Native Telemetry & Threat Anomaly Detection Platform",
    version="1.3.2"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize Admission Database (PostgreSQL with graceful SQLite fallback)
admission_db = AdmissionDatabase(db_url=config.postgres_url)

# Mount Static Files & Templates for Web UI
current_dir = os.path.dirname(os.path.abspath(__file__))
static_dir = os.path.join(current_dir, "ui", "static")
templates_dir = os.path.join(current_dir, "ui", "templates")

app.mount("/static", StaticFiles(directory=static_dir), name="static")
templates = Jinja2Templates(directory=templates_dir)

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
    username=config.elasticsearch_user,
    password=config.elasticsearch_password,
    api_key=config.elasticsearch_api_key,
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

def get_current_user_from_request(request: Request) -> Optional[Dict[str, Any]]:
    session_cookie = request.cookies.get("aetheris_session")
    return verify_session_token(session_cookie)

# ------------------------------------------------------------------------------
# UI Routes & Tenant-Filtered Views
# ------------------------------------------------------------------------------

@app.get("/", response_class=RedirectResponse)
def root_redirect(request: Request):
    user = get_current_user_from_request(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    return RedirectResponse(url="/dashboard", status_code=302)

@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    user = get_current_user_from_request(request)
    if user:
        return RedirectResponse(url="/dashboard", status_code=302)
    return templates.TemplateResponse("login.html", {"request": request, "error": None})

@app.post("/login", response_class=HTMLResponse)
async def login_submit(request: Request):
    form_data = await request.form()
    username = form_data.get("username", "").strip()
    password = form_data.get("password", "").strip()

    user = admission_db.authenticate_user(username, password)
    if not user:
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "Identifiants invalides. Veuillez réessayer."},
            status_code=401
        )

    # Set secure session cookie with role and client_id
    token = create_session_token(user)
    resp = RedirectResponse(url="/dashboard", status_code=302)
    resp.set_cookie(
        key="aetheris_session",
        value=token,
        httponly=True,
        max_age=86400,
        samesite="lax"
    )
    return resp

@app.get("/logout")
def logout():
    resp = RedirectResponse(url="/login", status_code=302)
    resp.delete_cookie(key="aetheris_session")
    return resp

@app.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request):
    # Enforce Session Verification
    user = get_current_user_from_request(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)

    all_alerts = dispatcher.dispatched_history[-50:]
    all_alerts.reverse()

    # Multi-tenant isolation filter:
    # If client user: only see their own telemetry alarms
    # If admin/auditor: see all alarms
    client_id = user.get("client_id")
    client_data = None
    if user.get("role") == "client" and client_id:
        alerts = [a for a in all_alerts if a.get("client_id") == client_id]
        client_data = admission_db.get_client(client_id)
    else:
        alerts = all_alerts

    clients = admission_db.list_clients()

    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "user": user,
            "client_data": client_data,
            "alerts": alerts,
            "clients": clients,
            "config": config,
            "es_client": es_client,
            "admission_db": admission_db
        }
    )

# ------------------------------------------------------------------------------
# Admission & Professional Licensing API
# ------------------------------------------------------------------------------

@app.get("/api/v1/admission/clients", tags=["Admission"])
def get_admission_clients():
    return {"clients": admission_db.list_clients()}

@app.post("/api/v1/admission/license/create", tags=["Licensing"])
def create_client_license(
    client_id: str,
    name: str,
    tier: str = "ENTERPRISE",
    duration_days: int = 365,
    max_nodes: int = 50,
    password: Optional[str] = None,
    environment: str = "production"
):
    result = admission_db.create_client_with_license(
        client_id=client_id,
        name=name,
        environment=environment,
        tier=tier,
        duration_days=duration_days,
        max_nodes=max_nodes,
        user_password=password if password else None
    )
    return result

@app.post("/api/v1/admission/license/extend", tags=["Licensing"])
def extend_client_license(client_id: str, extra_days: int = 30):
    result = admission_db.extend_client_license(client_id, extra_days)
    if not result:
        raise HTTPException(status_code=404, detail="Client not found")
    return result

@app.post("/api/v1/admission/{client_id}", tags=["Admission"])
def set_admission(client_id: str, status: str = "APPROVED"):
    status = status.upper()
    if status not in ("APPROVED", "REVOKED", "PENDING"):
        raise HTTPException(status_code=400, detail="Status must be APPROVED, REVOKED, or PENDING")
    updated = admission_db.set_client_status(client_id, status)
    return {"client_id": client_id, "status": status, "updated": updated}

# ------------------------------------------------------------------------------
# Core Ingestion & Telemetry Pipeline
# ------------------------------------------------------------------------------

@app.get("/health", tags=["System"])
def health_check():
    return {
        "status": "online",
        "engine": "Aetheris Core v1.3.2 (License Engine + Multi-Tenant Portals)",
        "config_file": config.config_path,
        "active_detectors": ["brute_force", "latency_drift", "error_spike"],
        "database": {
            "postgres_connected": admission_db.is_postgres_connected,
            "engine_type": admission_db.engine_type,
            "url": config.postgres_url
        },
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
    """Unified Ingestion Pipeline: Verify License & Admission -> Detect -> Store -> Notify"""
    client_id = event_dict.get("client_id", "unknown")

    # Verify Client Admission & Active Non-Expired License
    if not admission_db.is_client_admitted(client_id):
        logger.warning(f"Rejected telemetry from unadmitted/expired client: {client_id}")
        return []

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
