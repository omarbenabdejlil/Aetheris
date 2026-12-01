#!/usr/bin/env bash
# ==============================================================================
# Aetheris Helm Chart Packaging Script for Artifact Hub & GitHub Pages
# ==============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CHARTS_DIR="${SCRIPT_DIR}/docs/charts"
HELM_SRC="${SCRIPT_DIR}/deploy/helm"

echo "================================================================="
echo "   📦 PACKAGING AETHERIS HELM CHARTS FOR ARTIFACT HUB"
echo "================================================================="

mkdir -p "${CHARTS_DIR}"

echo "[1/3] Packaging aetheris-agent chart..."
helm package "${HELM_SRC}/aetheris-agent" -d "${CHARTS_DIR}"

echo "[2/3] Packaging aetheris-server chart..."
helm package "${HELM_SRC}/aetheris-server" -d "${CHARTS_DIR}"

echo "[3/3] Generating Helm repo index.yaml..."
helm repo index "${CHARTS_DIR}" --url https://raw.githubusercontent.com/omarbenabdejlil/Aetheris/main/docs/charts

echo "✅ Charts packaged successfully into ${CHARTS_DIR}!"
ls -la "${CHARTS_DIR}"
