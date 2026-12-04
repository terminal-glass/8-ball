#!/usr/bin/env bash
# 8ball-jets-offer.sh - offer 8-BALL Jets when no local model fits or passes 8.2.
#
# Jets runs an Ollama cloud model through the local Ollama service, so no model
# weights are stored on the machine. It needs internet and a free ollama.com
# sign-in. Sourced by every bash 8.2 stage.
#
#   eightball_offer_jets [reason]   -> 0 and sets EIGHTBALL_JETS_MODEL when Jets answers
#
# EIGHTBALL_JETS=yes  accept without asking (unattended)
# EIGHTBALL_JETS=no   never offer (callers that make their own offer, e.g. option 3)
# EIGHTBALL_JETS_MODEL_DEFAULT  cloud model to use (default gemma4:31b-cloud)
# EIGHTBALL_JETS_TTY  where to read the answer (default /dev/tty)

EIGHTBALL_JETS_MODEL=""

eightball__jets_ask() {
  local tty="${EIGHTBALL_JETS_TTY:-/dev/tty}" answer=""
  case "${EIGHTBALL_JETS:-ask}" in
    yes|YES|1|true) return 0 ;;
    no|NO|0|false) return 1 ;;
  esac
  { : <"$tty"; } 2>/dev/null || return 1
  printf 'Use 8-BALL Jets instead? [y/N] ' >"${EIGHTBALL_JETS_TTY_OUT:-/dev/tty}" 2>/dev/null || printf 'Use 8-BALL Jets instead? [y/N] '
  IFS= read -r answer <"$tty" || return 1
  [[ "$answer" =~ ^[Yy]([Ee][Ss])?$ ]]
}

eightball_offer_jets() {
  local reason="${1:-No local model fits this machine.}"
  local model="${EIGHTBALL_JETS_MODEL_DEFAULT:-gemma4:31b-cloud}"
  case "${EIGHTBALL_JETS:-ask}" in no|NO|0|false) return 1 ;; esac
  cat >&2 <<EOF

${reason}
8-BALL Jets can run ${model} in the Ollama cloud instead. No model weights
are stored here; it needs internet access and a free ollama.com sign-in.
EOF
  eightball__jets_ask || { echo "Jets not selected." >&2; return 1; }
  command -v ollama >/dev/null 2>&1 || { echo "Ollama is not installed, so Jets cannot start." >&2; return 1; }
  echo "Sign in to Ollama: open the link below, approve, then come back here." >&2
  ollama signin >&2 || echo "ollama signin did not finish." >&2
  if ollama run "$model" "Reply with OK." >/dev/null 2>&1; then
    EIGHTBALL_JETS_MODEL="$model"
    echo "8-BALL Jets is answering with ${model}." >&2
    return 0
  fi
  echo "Jets did not answer. After 'ollama signin' works, run: ollama run ${model}" >&2
  return 1
}
