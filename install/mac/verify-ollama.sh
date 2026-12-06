#!/usr/bin/env bash
# verify-ollama.sh - download the official Ollama app and check its Developer ID
# signature and Gatekeeper (notarization) status without installing it.
# Used by the macOS CI job as evidence for the verified-Ollama requirement.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MAC_LOG_PREFIX="verify-ollama"
# shellcheck source=lib/macos-common.sh
source "${SCRIPT_DIR}/lib/macos-common.sh"
mac_require_darwin
OLLAMA_VERIFY_ONLY=1 mac_install_ollama_app
