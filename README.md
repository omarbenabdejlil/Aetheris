<p align="center">
  <img src="docs/assets/aetheris.png" alt="Aetheris Engine Logo" width="180"/>
</p>

<h1 align="center">Aetheris Engine (v1.2.0)</h1>

<p align="center">
  <strong>AI-Native Observability & Predictive Threat Detection Engine</strong><br/>
  <em>Unified Telemetry & Predictive Anomaly Platform with Elasticsearch Data Streams, Loki & Centralized YAML Topology</em>
</p>

<p align="center">
  <a href="#"><img src="https://img.shields.io/badge/Architecture-Zero--Trust-00C853.svg" alt="Architecture: Zero-Trust"/></a>
  <a href="#"><img src="https://img.shields.io/badge/Storage-ES%20DataStreams%20%7C%20Loki-purple.svg" alt="Storage"/></a>
  <a href="#"><img src="https://img.shields.io/badge/Config-aetheris.yaml%20Unified-blue.svg" alt="Config"/></a>
  <a href="#"><img src="https://img.shields.io/badge/Telemetry-OTel--Compatible-orange.svg" alt="Telemetry"/></a>
  <a href="#"><img src="https://img.shields.io/badge/Status-Conference--Ready-blue.svg" alt="Status"/></a>
</p>

---

## 1. Executive Summary & Conference Pitch

Traditional monitoring tools (SIEMs, APMs) are fragmented: logs live in one tool, metrics in another, and security rules trigger only *after* damage has occurred. 

**Aetheris** changes the paradigm:
1. **Zero-Tamper Edge Agent:** Compiled, high-performance, lightweight collector deployed at the client edge that streams enriched event telemetry securely without exposing code or credentials.
2. **Unified Configuration (`aetheris.yaml`):** Single declarative source of truth defining all endpoints (Engine, Elasticsearch Data Streams, Loki, Webhooks Teams/Slack/Discord, and detection thresholds).
3. **Real-Time Cross-Correlation Engine:** Fuses application performance telemetry (latencies, queries, endpoints) with security events (SSH, auth failures, privilege abuse, abnormal payloads).
4. **Elasticsearch Data Streams (ILM Optimized):** Production-grade indexing into append-only Data Streams (`logs-aetheris.*`, `alerts-aetheris.*`) with hot/warm/cold/delete lifecycle and `best_compression` to cut storage costs by 40%.
5. **Grafana Loki Dual-Stack:** Zero-overhead label-based log streaming for instant debugging.
6. **Multi-Tenant Adaptive Alerts:** Dispatches contextual notifications directly to the customer's operational tool of choice (**Microsoft Teams, Slack, Discord, Email/Webhooks**) with severity, trace identifiers, and recommended mitigation actions.

---

## 2. High-Level Architecture

```mermaid
flowchart TD
    subgraph Config["Unified Topology & Config Layer"]
        YAML["📄 aetheris.yaml\n(Single Source of Truth)"]
    end

    subgraph Edge["Client Infrastructure (Zero-Overhead Edge)"]
        APP["Application Workloads"] -->|Stdout / JSON Logs| AGENT["Aetheris Edge Agent"]
        SYS["System / Auth Logs (/var/log/secure)"] -->|File Watcher| AGENT
        METRICS["Node / Host Metrics"] -->|eBPF & Procfs| AGENT
    end

    subgraph Transport["Secure Transport Layer"]
        AGENT -->|mTLS / HMAC HTTPS API| INGEST["Ingestion API (/api/v1/telemetry)"]
    end

    subgraph Aetheris_Core["Aetheris Core Engine (Cloud Platform)"]
        YAML -.->|Load Settings & Endpoints| INGEST
        INGEST --> BUFFER["Event Buffer & Stream Router"]
        BUFFER --> ANALYZER["Adaptive Anomaly & Threat Engine"]
        
        subgraph Detectors["Integrated Detection Modules"]
            D1["Brute Force Detector\n(Sliding Window Token Bucket)"]
            D2["Latency Drift & Degradation\n(Statistical Median & P95/P99)"]
            D3["Error Surge & Exploit Scanner\n(4xx/5xx Spike & Malicious Payloads)"]
        end

        ANALYZER --> D1
        ANALYZER --> D2
        ANALYZER --> D3

        D1 --> DISPATCHER["Alert Routing Engine"]
        D2 --> DISPATCHER
        D3 --> DISPATCHER
        
        BUFFER -->|Non-blocking Async Bulk| ES_DS[("Elasticsearch Data Streams\n(ILM: Hot/Warm/Cold/Delete)")]
        BUFFER -->|Push API /streams| LOKI_DS[("Grafana Loki\n(Label Streams)")]
        D1 -.->|Index Alert Event| ES_DS
        D2 -.->|Index Alert Event| ES_DS
        D3 -.->|Index Alert Event| ES_DS
    end

    subgraph Customer_Channels["Customer Notification Ecosystem"]
        DISPATCHER -->|Adaptive Cards| TEAMS["Microsoft Teams"]
        DISPATCHER -->|Interactive Blocks| SLACK["Slack"]
        DISPATCHER -->|Rich Embeds| DISCORD["Discord"]
        DISPATCHER -->|JSON Payload| WEBHOOK["Generic Webhook / SIEM"]
    end
```

---

## 3. Unified Configuration Format (`aetheris.yaml`)

Aetheris centralizes all endpoints and operational parameters in a clean, human-readable file:

```yaml
version: "1.1"

server:
  host: "0.0.0.0"
  port: 8088
  api_prefix: "/api/v1"

client:
  id: "conf-demo-corp"
  name: "Conference Demo Enterprise"

storage:
  elasticsearch:
    enabled: true
    url: "http://localhost:9200"
    ilm:
      policy_name: "aetheris-ilm-policy"
      max_primary_shard_size: "30gb"
      max_age: "7d"
      max_docs: 20000000
    sharding:
      primary_shards: 1
      replicas: 1
      codec: "best_compression"
  loki:
    enabled: true
    url: "http://localhost:3100"

channels:
  teams:
    enabled: true
    webhook_url: "https://your-teams-webhook-url"
  slack:
    enabled: true
    webhook_url: "https://your-slack-webhook-url"
  discord:
    enabled: true
    webhook_url: "https://your-discord-webhook-url"

detectors:
  brute_force:
    failure_threshold: 5
    window_seconds: 30
  latency_drift:
    baseline_window: 50
    anomaly_multiplier: 2.5
    min_threshold_ms: 500.0
  error_spike:
    error_threshold: 4
    window_seconds: 20
```

---

## 4. Elasticsearch Best Practices: Data Streams & ILM

Aetheris auto-configures the cluster with:

1. **Composable Index Template (`aetheris-telemetry-template`)**:
   - Matches: `logs-aetheris.*` and `alerts-aetheris.*`
   - Data Stream enabled: `{ "data_stream": {} }`
   - **Sharding Rule:** 1 primary shard per data stream, avoiding over-sharding anti-patterns on smaller streams.
   - **Compression:** `index.codec: best_compression` (DEFLATE).
2. **Automated ILM Policy (`aetheris-ilm-policy`)**:
   - **Hot Phase:** Rollover on **30 GB** primary shard size, **20,000,000 documents**, or **7 days**.
   - **Warm Phase (after 7 days):** Force-merge down to **1 segment** (`max_num_segments: 1`), read-only.
   - **Cold Phase (after 30 days):** Lower storage priority.
   - **Delete Phase (after 90 days):** Clean retention deletion.

---

## 5. End-to-End Threat Detection Flow

```mermaid
sequenceDiagram
    autonumber
    participant Attacker as External Actor / Attacker
    participant ClientApp as Client Service (e.g. Web / DB)
    participant Agent as Aetheris Agent
    participant Core as Aetheris Threat Engine
    participant ES as Elasticsearch Data Streams
    participant Channel as Ops Channel (Teams/Slack/Discord)

    Attacker->>ClientApp: Rapid password guessing attempts (POST /api/login)
    ClientApp-->>Agent: Emits 401 Unauthorized log entries
    Agent->>Core: Batched encrypted telemetry payload
    Core->>ES: Async index to logs-aetheris.client-corp
    Core->>Core: Evaluate sliding window rule (Threshold: >5 fails / 30s)
    Core->>Core: Anomaly Correlated: BruteForceDetected (Severity: CRITICAL)
    Core->>ES: Async index to alerts-aetheris.client-corp
    Core->>Channel: Dispatch rich security alert with IP, Username & Remediation
    Note over Channel: Ops team blocks attacker IP instantly
```

---

## 6. Quick Start & Conference Demo

### 1. Launch Engine (Stand-alone or with Docker Compose)
```bash
# Stand-alone (reads aetheris.yaml automatically)
cd engine
pip install -r requirements.txt
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8088

# Full stack (Engine + Elasticsearch + Kibana + Loki)
docker compose up -d
```

### 2. Run the Conference Attack Simulator
```bash
cd demo
./simulate_attack.sh
```
