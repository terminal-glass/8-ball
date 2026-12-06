#!/usr/bin/env bash
# uninstall.sh - remove what the free 8-BALL Mac install added.
#
#   bash uninstall.sh                 # remove the model 8-BALL pulled and its state folder
#   bash uninstall.sh --remove-ollama # also remove Ollama.app, but only if 8-BALL installed it
#   bash uninstall.sh --dry-run       # list what would be removed
#
# It never removes models that were on the Mac before 8-BALL ran, never touches
# ~/.ollama as a whole, and never removes an Ollama.app the user installed.
# Written for the bash 3.2 that ships with macOS.
set -euo pipefail

ROOT="${EIGHTBALL_ROOT:-${HOME}/Library/Application Support/8-BALL}"
LOGS="${HOME}/Library/Logs/8-BALL"
REMOVE_OLLAMA=0
DRY_RUN=0

for arg in "$@"; do
  case "$arg" in
    --remove-ollama) REMOVE_OLLAMA=1 ;;
    --dry-run) DRY_RUN=1 ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) echo "Unknown option: $arg" >&2; exit 1 ;;
  esac
done

[[ "$(id -u)" -ne 0 ]] || { echo "Run this as yourself, not with sudo." >&2; exit 1; }

say() { printf '[uninstall] %s\n' "$*"; }
do_rm() {
  if [[ "$DRY_RUN" -eq 1 ]]; then say "would remove $1"; else rm -rf "$1"; say "removed $1"; fi
}

find_ollama_cli() {
  local c
  for c in "$(command -v ollama 2>/dev/null || true)" \
           /Applications/Ollama.app/Contents/Resources/ollama \
           "${HOME}/Applications/Ollama.app/Contents/Resources/ollama"; do
    [[ -n "$c" && -x "$c" ]] && { printf '%s' "$c"; return 0; }
  done
  return 1
}

# 1. The model 8-BALL selected, unless it was already installed before.
model=""
if [[ -f "${ROOT}/8ball-result.json" ]]; then
  model="$(/usr/bin/plutil -extract selected_model raw -o - "${ROOT}/8ball-result.json" 2>/dev/null || true)"
fi
case "$model" in
  ""|none|*-cloud|*:cloud) say "no local model to remove" ;;
  *)
    baseline="${ROOT}/.models-before-8ball"
    [[ -f "$baseline" ]] || baseline="${ROOT}/.models-before-trial"
    if grep -Fxq "$model" "$baseline" 2>/dev/null; then
      say "keeping ${model}: it was on this Mac before 8-BALL"
    elif cli="$(find_ollama_cli)"; then
      if [[ "$DRY_RUN" -eq 1 ]]; then say "would run: ollama rm ${model}"
      else
        # ollama rm needs the server; open the app if it isn't running.
        if ! "$cli" list >/dev/null 2>&1; then
          open -a Ollama >/dev/null 2>&1 || true
          for _ in 1 2 3 4 5 6 7 8 9 10; do "$cli" list >/dev/null 2>&1 && break; sleep 2; done
        fi
        if "$cli" rm "$model" >/dev/null 2>&1; then say "removed model ${model}"
        else say "couldn't remove model ${model}; open Ollama and run: ollama rm ${model}"
        fi
      fi
    else
      say "Ollama is not installed; nothing to remove for ${model}"
    fi
    ;;
esac

# 2. Ollama.app, only on request and only if 8-BALL installed it.
if [[ "$REMOVE_OLLAMA" -eq 1 ]]; then
  marker="${ROOT}/.ollama-installed-by-8ball"
  if [[ -f "$marker" ]]; then
    app="$(head -n1 "$marker")"
    case "$app" in
      /Applications/Ollama.app|"${HOME}/Applications/Ollama.app")
        [[ "$DRY_RUN" -eq 1 ]] || osascript -e 'quit app "Ollama"' >/dev/null 2>&1 || true
        do_rm "$app" ;;
      *) say "unexpected Ollama path in marker, left alone: $app" ;;
    esac
  else
    say "Ollama.app was not installed by 8-BALL, so it stays"
  fi
fi

# 3. 8-BALL state and logs.
[[ -d "$ROOT" ]] && do_rm "$ROOT"
[[ -d "$LOGS" ]] && do_rm "$LOGS"
say "done"
