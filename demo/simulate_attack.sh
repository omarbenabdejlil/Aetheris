#!/usr/bin/env bash
# ==============================================================================
# Aetheris Conference Demo: Attack & Anomaly Live Simulator
# ==============================================================================

set -e

CORE_URL="${AETHERIS_URL:-http://127.0.0.1:8088}"
CLIENT_ID="conf-demo-corp"
ATTACKER_IP="203.0.113.42"

echo "================================================================="
echo "   🚀 LAUNCHING AETHERIS ANOMALY & THREAT SIMULATION DEMO"
echo "================================================================="
echo "Target Platform: ${CORE_URL}"
echo "Monitored Client: ${CLIENT_ID}"
echo ""

# 1. Check if Engine is alive
echo "[1/3] Checking Aetheris Engine connectivity..."
HEALTH=$(curl -s -m 3 "${CORE_URL}/health" || true)
if [[ -z "$HEALTH" ]]; then
  echo "❌ Aetheris Engine not reachable on ${CORE_URL}."
  echo "Please start the engine first with: cd engine && python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8088"
  exit 1
fi
echo "✅ Core is healthy: ${HEALTH}"
echo ""

# 2. Simulate Credential Stuffing / Brute Force Attack
echo "[2/3] 💥 Simulating Credential Stuffing / Brute Force Attack from ${ATTACKER_IP}..."
for i in {1..6}; do
  echo "  -> Attempt $i/6: Login failure with username 'admin'"
  curl -s -X POST "${CORE_URL}/api/v1/telemetry" \
    -H "Content-Type: application/json" \
    -d "{
      \"client_id\": \"${CLIENT_ID}\",
      \"host\": \"edge-auth-01\",
      \"source_ip\": \"${ATTACKER_IP}\",
      \"target_user\": \"admin\",
      \"status_code\": 401,
      \"message\": \"Failed password for invalid user admin from ${ATTACKER_IP}\"
    }" | grep -o '"anomalies_detected":[0-9]*' || true
  sleep 0.2
done
echo "✅ Brute force attack batch completed."
echo ""

# 3. Simulate Performance Degradation / Severe Latency Surge
echo "[3/3] 📉 Simulating Latency Surge on Critical Endpoint (/api/v1/payment)..."
# Feed normal baseline first (10 requests at ~80ms)
for i in {1..12}; do
  curl -s -X POST "${CORE_URL}/api/v1/telemetry" \
    -H "Content-Type: application/json" \
    -d "{
      \"client_id\": \"${CLIENT_ID}\",
      \"host\": \"prod-payment-svc\",
      \"endpoint\": \"/api/v1/payment\",
      \"status_code\": 200,
      \"duration_ms\": 85.0
    }" > /dev/null
done
echo "  -> Baseline latency trained (85ms)."

# Inject massive latency spike (1850ms)
echo "  -> Injecting Anomaly: Latency Spike (1850ms)!"
curl -s -X POST "${CORE_URL}/api/v1/telemetry" \
  -H "Content-Type: application/json" \
  -d "{
    \"client_id\": \"${CLIENT_ID}\",
    \"host\": \"prod-payment-svc\",
    \"endpoint\": \"/api/v1/payment\",
    \"status_code\": 200,
    \"duration_ms\": 1850.0
  }" | grep -o '"anomalies_detected":[0-9]*' || true
echo ""

# 4. View Dispatched Alerts History
echo "================================================================="
echo "   📊 AUDIT & DETECTED ANOMALIES (AETHERIS THREAT REPORT)"
echo "================================================================="
curl -s "${CORE_URL}/api/v1/alerts/history" | python3 -m json.tool || true
echo ""
echo "🎉 Demo Completed! Real-time alerts successfully generated and routed."
