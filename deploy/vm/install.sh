#!/usr/bin/env bash
# ==============================================================================
# Aetheris Agent - Standalone Linux VM / Server Installer
# Installs binary, configures systemd service, and starts collection
# ==============================================================================

set -e

CLIENT_ID="${1:-conf-demo-corp}"
ENDPOINT="${2:-https://api.aetheris.io/api/v1/telemetry/batch}"
LOG_FILE="${3:-/var/log/syslog}"
API_KEY="${4:-}"

echo "================================================================="
echo "   🛡️ INSTALLING AETHERIS AGENT ON STANDALONE LINUX SERVER"
echo "================================================================="
echo "Client ID: ${CLIENT_ID}"
echo "Endpoint:  ${ENDPOINT}"
echo "Log file:  ${LOG_FILE}"

if [[ $EUID -ne 0 ]]; then
   echo "❌ This script must be run as root (or with sudo)."
   exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_SOURCE="${SCRIPT_DIR}/../../agent/dist/aetheris-agent"

if [[ ! -f "${BIN_SOURCE}" ]]; then
  echo "Compiling hardened binary first..."
  (cd "${SCRIPT_DIR}/../../agent" && ./build.sh)
fi

echo "[1/3] Copying hardened binary to /usr/local/bin/aetheris-agent..."
cp "${BIN_SOURCE}" /usr/local/bin/aetheris-agent
chmod 755 /usr/local/bin/aetheris-agent

echo "[2/3] Writing environment config to /etc/aetheris/agent.env..."
mkdir -p /etc/aetheris
cat <<EOF > /etc/aetheris/agent.env
AETHERIS_CLIENT_ID="${CLIENT_ID}"
AETHERIS_ENDPOINT="${ENDPOINT}"
AETHERIS_LOG_FILE="${LOG_FILE}"
AETHERIS_API_KEY="${API_KEY}"
EOF
chmod 600 /etc/aetheris/agent.env

echo "[3/3] Installing systemd unit..."
cp "${SCRIPT_DIR}/aetheris-agent.service" /etc/systemd/system/aetheris-agent.service
systemctl daemon-reload
systemctl enable aetheris-agent

echo "✅ Aetheris Agent installed successfully!"
echo "To start the service now, run: systemctl start aetheris-agent"
echo "To check status: systemctl status aetheris-agent"
