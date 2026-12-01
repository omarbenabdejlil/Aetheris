#!/usr/bin/env bash
# ==============================================================================
# Aetheris Hardened Agent Compiler
# Strips symbols, removes build paths, disables CGO, prevents reverse engineering
# ==============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DIST_DIR="${SCRIPT_DIR}/dist"
mkdir -p "${DIST_DIR}"

OUTPUT_BINARY="${DIST_DIR}/aetheris-agent"

echo "================================================================="
echo "   🛡️ COMPILING HARDENED AETHERIS CLIENT AGENT"
echo "================================================================="
echo "Target output: ${OUTPUT_BINARY}"

# Hardened compilation flags:
# -trimpath : Removes all file system paths of the build machine from the binary
# -ldflags="-s -w" :
#    -s : Strips symbol table and debug information (DWARF)
#    -w : Disables DWARF generation (prevents gdb / objdump symbol tracing)
#    -buildid= : Removes internal Go build hash for zero fingerprinting
# CGO_ENABLED=0 : Pure static binary with no external glibc dynamic linking

cd "${SCRIPT_DIR}"
CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build \
  -trimpath \
  -ldflags="-s -w -buildid=" \
  -o "${OUTPUT_BINARY}" \
  cmd/aetheris-agent/main.go

echo "✅ Compilation successful!"
echo ""
echo "Security Audit on built binary:"
file "${OUTPUT_BINARY}"
echo "Binary size: $(du -h "${OUTPUT_BINARY}" | cut -f1)"
echo ""

if command -v upx >/dev/null 2>&1; then
  echo "Packing binary with UPX for additional layer of compression & anti-tamper..."
  upx -q -9 "${OUTPUT_BINARY}" || true
else
  echo "💡 Tip: Install 'upx' (sudo apt install upx-ucl) to add runtime payload compression/packing."
fi

echo "================================================================="
echo "   🎉 Hardened standalone binary ready for client deployment!"
echo "================================================================="
