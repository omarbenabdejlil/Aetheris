# Aetheris Agent - Client Onboarding Guide (Helm Chart)

The **Aetheris Agent** is a lightweight, compiled edge collector designed to stream telemetry and security logs securely to the Aetheris Threat Detection Platform.

---

## 1. Quick Start: Mode 1 - Cluster-Wide DaemonSet (Recommended)

In this mode, Kubernetes schedules one agent per worker node. The agent tails `/var/log/pods` with zero code changes needed on client workloads.

```bash
# 1. Add your client parameters and install
helm install aetheris-agent ./deploy/helm/aetheris-agent \
  --namespace aetheris-system \
  --create-namespace \
  --set aetheris.endpoint="https://api.aetheris.io/api/v1/telemetry/batch" \
  --set aetheris.clientId="client-enterprise-01" \
  --set aetheris.apiKey="aeth_live_your_token_here"
```

Verify deployment:
```bash
kubectl get daemonset -n aetheris-system
kubectl logs -n aetheris-system -l app.kubernetes.io/name=aetheris-agent --tail=50
```

---

## 2. Quick Start: Mode 2 - Application-Scoped Sidecar

If the client prefers to audit only a single specific sensitive deployment (e.g., payment gateway):

```bash
# 1. Deploy secrets and sidecar reference
helm install aetheris-agent ./deploy/helm/aetheris-agent \
  --namespace my-app-namespace \
  --set mode=sidecar \
  --set aetheris.endpoint="https://api.aetheris.io/api/v1/telemetry/batch" \
  --set aetheris.clientId="client-enterprise-01" \
  --set aetheris.apiKey="aeth_live_your_token_here" \
  --set sidecar.logPath="/var/log/app/access.log"
```

2. Add the sidecar container snippet generated in the ConfigMap to your application `Deployment` manifest.

---

## 3. Configuration Parameters

| Parameter | Description | Default |
| :--- | :--- | :--- |
| `mode` | Deployment mode (`daemonset` or `sidecar`) | `daemonset` |
| `aetheris.endpoint` | Central Aetheris ingestion gateway URL | `https://api.aetheris.io/...` |
| `aetheris.clientId` | Unique approved client tenant ID | `conf-demo-corp` |
| `aetheris.apiKey` | Optional client HMAC secret token | `""` |
| `daemonset.logPath` | Host node log path to scrape | `/var/log/pods` |
| `resources.limits.cpu` | CPU limit | `100m` |
| `resources.limits.memory` | Memory limit | `64Mi` |
