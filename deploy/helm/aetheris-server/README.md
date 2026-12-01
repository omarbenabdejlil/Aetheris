# Aetheris Server Helm Chart

Production Helm Chart for deploying the **Aetheris Core Platform**:
- **Stateless Aetheris Engine (API + Web Console)** with Horizontal Pod Autoscaler (HPA)
- **Bundled PostgreSQL 15 Database (StatefulSet with Persistent Volume Claim)**
- **Ingress TLS** with cert-manager integration
- **Elasticsearch Data Streams Remote Connector**

---

## 1. Quick Start Installation

```bash
# 1. Install the full platform in your Kubernetes cluster
helm install aetheris-server ./deploy/helm/aetheris-server \
  --namespace aetheris-core \
  --create-namespace \
  --set ingress.hosts[0].host="console.votredomaine.com" \
  --set elasticsearch.url="https://es.ismailsaghraoui.com" \
  --set elasticsearch.password="votre_mot_de_passe"
```

## 2. Architecture & Multi-Tenancy

- **PostgreSQL:** Configured in **Shared Multi-Tenant mode with Tenant-ID Isolation**. Manages user accounts, cryptographic licenses, and client admissions.
- **Elasticsearch:** Manages telemetry in **Isolated Data Streams** (`logs-aetheris.<client_id>`).
