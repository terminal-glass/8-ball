#!/usr/bin/env bash
# 8ball.sh - 8-BALL installer menu for macOS (Apple Silicon and Intel).
#
#   1) Hardware test and free trial   8-BALL trial-install.sh (notice only)
#   2) ColorsChat AI (paid license)   ColorsChat AI paid installer
#   3) Terminal Glass agent           Terminal Glass bundle (install-mac.sh)
#   4) 9-Ball                         9-Ball Mac installer (OpenClaw)
#
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/terminal-glass/8-ball/main/install/mac/8ball.sh | bash
#   bash 8ball.sh                   # show the menu (run as yourself, not sudo)
#   bash 8ball.sh --option 1        # skip the menu
#
# Anything after "--" is passed to the chosen installer, for example:
#   bash 8ball.sh --option 1 -- --model qwen3:0.6b
#
# This menu holds no license logic. Option 2 downloads the paid installer
# from the URL in COLORSCHAT_INSTALLER_URL and runs it only after it matches
# the required COLORSCHAT_INSTALLER_SHA256; that installer asks for the
# license agreement and key itself. Option 4's installer asks for the
# agreement itself.
#
# Written for the bash 3.2 that ships with macOS.
set -euo pipefail

MENU_VERSION="1.0.0"
EIGHTBALL_REPO="${EIGHTBALL_REPO:-terminal-glass/8-ball}"
NINEBALL_REPO="${NINEBALL_REPO:-terminal-glass/9-ball}"
EIGHTBALL_MENU_REF="${EIGHTBALL_MENU_REF:-main}"
NINEBALL_REF="${NINEBALL_REF:-main}"
TRIAL_URL="${EIGHTBALL_TRIAL_URL:-https://raw.githubusercontent.com/${EIGHTBALL_REPO}/${EIGHTBALL_MENU_REF}/install/mac/trial-install.sh}"
NINEBALL_URL="${NINEBALL_INSTALLER_URL:-https://raw.githubusercontent.com/${NINEBALL_REPO}/${NINEBALL_REF}/OpenClaw-Installer-Mac}"
PAID_URL="${COLORSCHAT_INSTALLER_URL:-}"
PAID_SHA256="${COLORSCHAT_INSTALLER_SHA256:-}"
STORE_URL="https://colors.chat"
GLASS_URL="https://terminal.glass"
GLASS_DIR="${GLASS_BUNDLE_DIR:-}"
GLASS_BUNDLE="${GLASS_BUNDLE_URL:-}"
GLASS_SHA256="${GLASS_BUNDLE_SHA256:-}"
NINEBALL_BUNDLE="${NINEBALL_BUNDLE_URL:-}"
NINEBALL_SHA256="${NINEBALL_BUNDLE_SHA256:-}"

CHOICE="${EIGHTBALL_MENU_OPTION:-}"
PASS_ARGS=()
WORK_DIR=""

if [[ -t 1 && -z "${NO_COLOR:-}" ]]; then
  C_CYAN=$'\033[1;36m'; C_YELLOW=$'\033[1;33m'; C_RED=$'\033[1;31m'; C_DIM=$'\033[2m'; C_RESET=$'\033[0m'
else
  C_CYAN=''; C_YELLOW=''; C_RED=''; C_DIM=''; C_RESET=''
fi

die() { printf '%s%s%s\n' "$C_RED" "$*" "$C_RESET" >&2; exit 1; }

usage() {
  cat <<EOF
8-BALL installer menu ${MENU_VERSION} (macOS)

Usage: bash 8ball.sh [--option N] [-- installer options]

  1  Hardware test and free trial (no license needed)
  2  ColorsChat AI, paid license
  3  Terminal Glass agent (free; needs a bundle, see below)
  4  9-Ball (OpenClaw agent)

Options:
  --option N   Run option N without showing the menu
  -h, --help   Show this help

Environment:
  EIGHTBALL_MENU_OPTION        Same as --option
  COLORSCHAT_INSTALLER_URL     HTTPS link to the paid installer (option 2)
  COLORSCHAT_INSTALLER_SHA256  Expected SHA-256 of that installer (required for option 2)
  GLASS_BUNDLE_URL             HTTPS link to the Terminal Glass bundle (.tar.gz, option 3)
  GLASS_BUNDLE_SHA256          Expected SHA-256 of that bundle (required with the link)
  GLASS_BUNDLE_DIR             Use an unpacked Terminal Glass bundle on this machine (option 3)
  NINEBALL_BUNDLE_URL          HTTPS link to a 9-Ball Mac bundle (.tar.gz, option 4)
  NINEBALL_BUNDLE_SHA256       Expected SHA-256 of that bundle (required with the link)
EOF
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --option) [[ $# -ge 2 ]] || die "--option needs a number from 1 to 4."; CHOICE="$2"; shift 2 ;;
      --option=*) CHOICE="${1#--option=}"; shift ;;
      -h|--help) usage; exit 0 ;;
      --) shift; PASS_ARGS=("$@"); return 0 ;;
      *) die "Unknown option: $1 (see --help)" ;;
    esac
  done
}

check_host() {
  [[ "${EIGHTBALL_MENU_UNAME:-$(uname -s)}" == "Darwin" ]] || die "This menu is for macOS. On Ubuntu or Debian use install/ubuntu/8ball.sh."
  [[ "$(id -u)" -ne 0 ]] || die "Run this menu as yourself, not with sudo. Installers ask for your password when they need it."
  command -v curl >/dev/null 2>&1 || die "curl is required."
}

lower() { printf '%s' "$1" | tr '[:upper:]' '[:lower:]'; }

sha256_of() {
  if command -v shasum >/dev/null 2>&1; then shasum -a 256 "$1" | cut -d' ' -f1; else sha256sum "$1" | cut -d' ' -f1; fi
}

# bash 3.2 treats an empty array as unset under "set -u".
run_with_args() { bash "$@" ${PASS_ARGS[@]+"${PASS_ARGS[@]}"}; }

show_menu() {
  printf '\n%s🎱 8-BALL%s  private AI, sized to your machine\n\n' "$C_CYAN" "$C_RESET"
  printf '  1) Hardware test and free trial   %sno license needed%s\n' "$C_DIM" "$C_RESET"
  printf '  2) ColorsChat AI                  %spaid license%s\n' "$C_DIM" "$C_RESET"
  if [[ -n "$GLASS_DIR" || -n "$GLASS_BUNDLE" ]]; then
    printf '  3) Terminal Glass agent           %sfree%s\n' "$C_DIM" "$C_RESET"
  else
    printf '  3) Terminal Glass agent           %scoming soon%s\n' "$C_DIM" "$C_RESET"
  fi
  printf '  4) 9-Ball                         %sOpenClaw agent%s\n' "$C_DIM" "$C_RESET"
  printf '  q) Quit\n\n'
}

# Reads the choice from the terminal, so it works with "curl ... | bash".
ask_choice() {
  local tty=/dev/tty
  if ! { : <"$tty"; } 2>/dev/null; then
    die "No terminal to show the menu. Run again with --option 1, 2, 3 or 4."
  fi
  local answer
  while true; do
    show_menu
    printf 'Choose 1-4: ' >"$tty"
    IFS= read -r answer <"$tty" || exit 1
    case "$answer" in
      1|2|3|4) CHOICE="$answer"; return 0 ;;
      q|Q|quit|exit) exit 0 ;;
      *) printf 'Please type 1, 2, 3, 4 or q.\n' >"$tty" ;;
    esac
  done
}

make_work_dir() {
  WORK_DIR="$(mktemp -d /tmp/8ball-menu.XXXXXX)"
  chmod 700 "$WORK_DIR"
  trap 'rm -rf "$WORK_DIR"' EXIT
}

# fetch URL DEST: HTTPS only, fails on HTTP errors.
fetch() {
  local url="$1" dest="$2"
  case "$url" in
    https://*) ;;
    *) die "Refusing to download over a non-HTTPS link: $url" ;;
  esac
  curl -fsSL --proto '=https' --tlsv1.2 --retry 3 -o "$dest" "$url"
}

script_dir() {
  local src="${BASH_SOURCE[0]:-}"
  if [[ -n "$src" && "$src" != bash && -f "$src" ]]; then
    cd "$(dirname "$src")" && pwd
  fi
}

run_trial() {
  local dir local_trial
  dir="$(script_dir || true)"
  local_trial="${dir:+$dir/trial-install.sh}"
  if [[ -n "$local_trial" && -f "$local_trial" && -z "${EIGHTBALL_TRIAL_URL:-}" ]]; then
    exec bash "$local_trial" ${PASS_ARGS[@]+"${PASS_ARGS[@]}"}
  fi
  make_work_dir
  fetch "$TRIAL_URL" "$WORK_DIR/trial-install.sh" || die "Couldn't download the free trial installer from $TRIAL_URL"
  run_with_args "$WORK_DIR/trial-install.sh"
}

run_paid() {
  if [[ -z "$PAID_URL" || -z "$PAID_SHA256" ]]; then
    cat <<EOF

ColorsChat AI needs a license. Buy one at ${STORE_URL}.
Your purchase email has the installer link and its SHA-256. Both are
required; the installer is never run unless its SHA-256 matches. Then run:

  COLORSCHAT_INSTALLER_URL='<link from your email>' \\
  COLORSCHAT_INSTALLER_SHA256='<SHA-256 from your email>' \\
  bash 8ball.sh --option 2

EOF
    # A link without a checksum is refused, not run.
    [[ -n "$PAID_URL" ]] && die "COLORSCHAT_INSTALLER_SHA256 is required. Nothing was downloaded or run."
    return 0
  fi
  [[ "$PAID_SHA256" =~ ^[0-9a-fA-F]{64}$ ]] \
    || die "COLORSCHAT_INSTALLER_SHA256 must be a 64-character SHA-256. Nothing was downloaded or run."
  make_work_dir
  fetch "$PAID_URL" "$WORK_DIR/paid-install.sh" || die "Couldn't download the ColorsChat AI installer."
  local got
  got="$(sha256_of "$WORK_DIR/paid-install.sh")"
  if [[ "$got" != "$(lower "$PAID_SHA256")" ]]; then
    rm -f "$WORK_DIR/paid-install.sh"
    die "The ColorsChat AI installer failed its checksum. Nothing was installed."
  fi
  run_with_args "$WORK_DIR/paid-install.sh"
}

# Option 3 ships as a bundle (installer plus its knowledge library), either
# unpacked on this machine or as a .tar.gz with a required SHA-256.
run_glass() {
  if [[ -n "$GLASS_DIR" ]]; then
    [[ -f "$GLASS_DIR/install-mac.sh" ]] || die "GLASS_BUNDLE_DIR has no install-mac.sh: $GLASS_DIR"
    run_with_args "$GLASS_DIR/install-mac.sh"
    return
  fi
  if [[ -z "$GLASS_BUNDLE" ]]; then
    printf '\n%sTerminal Glass agent is coming soon.%s See %s for news.\n\n' "$C_YELLOW" "$C_RESET" "$GLASS_URL"
    return 0
  fi
  [[ "$GLASS_SHA256" =~ ^[0-9a-fA-F]{64}$ ]] \
    || die "GLASS_BUNDLE_SHA256 must be the bundle's 64-character SHA-256. Nothing was downloaded or run."
  make_work_dir
  fetch "$GLASS_BUNDLE" "$WORK_DIR/glass.tar.gz" || die "Couldn't download the Terminal Glass bundle."
  local got
  got="$(sha256_of "$WORK_DIR/glass.tar.gz")"
  [[ "$got" == "$(lower "$GLASS_SHA256")" ]] || die "The Terminal Glass bundle failed its checksum. Nothing was installed."
  if tar -tzf "$WORK_DIR/glass.tar.gz" | grep -qE '(^/|(^|/)\.\.(/|$))'; then
    die "The Terminal Glass bundle has unsafe paths. Nothing was installed."
  fi
  mkdir -p "$WORK_DIR/glass"
  tar -xzf "$WORK_DIR/glass.tar.gz" -C "$WORK_DIR/glass"
  local installer
  installer="$(find "$WORK_DIR/glass" -maxdepth 2 -name install-mac.sh -type f | head -n1)"
  [[ -n "$installer" ]] || die "The Terminal Glass bundle has no install-mac.sh."
  run_with_args "$installer"
}

# Download a .tar.gz bundle, check its SHA-256, refuse unsafe paths and unpack
# it into $WORK_DIR/$3. Prints nothing; dies on any failure.
fetch_bundle() {
  local url="$1" sha="$2" name="$3" label="$4" got
  [[ "$sha" =~ ^[0-9a-fA-F]{64}$ ]] \
    || die "${label}: the bundle SHA-256 must be 64 hex characters. Nothing was downloaded or run."
  fetch "$url" "$WORK_DIR/${name}.tar.gz" || die "Couldn't download the ${label} bundle."
  got="$(sha256_of "$WORK_DIR/${name}.tar.gz")"
  [[ "$got" == "$(lower "$sha")" ]] || die "The ${label} bundle failed its checksum. Nothing was installed."
  if tar -tzf "$WORK_DIR/${name}.tar.gz" | grep -qE '(^/|(^|/)\.\.(/|$))'; then
    die "The ${label} bundle has unsafe paths. Nothing was installed."
  fi
  mkdir -p "$WORK_DIR/${name}"
  tar -xzf "$WORK_DIR/${name}.tar.gz" -C "$WORK_DIR/${name}"
}

run_nineball() {
  make_work_dir
  if [[ -n "$NINEBALL_BUNDLE" ]]; then
    fetch_bundle "$NINEBALL_BUNDLE" "$NINEBALL_SHA256" nineball "9-Ball"
    local entry
    entry="$(find "$WORK_DIR/nineball" -maxdepth 3 \( -name install-mac.sh -o -name install.sh -o -name OpenClaw-Installer-Mac \) -type f | head -n1)"
    [[ -n "$entry" ]] || die "The 9-Ball bundle has no Mac installer entry."
    ( cd "$(dirname "$entry")" && run_with_args "$entry" )
    return
  fi
  local dest="$WORK_DIR/9ball-install.sh"
  fetch "$NINEBALL_URL" "$dest" || die "Couldn't download the 9-Ball installer from $NINEBALL_URL"
  if [[ ! -s "$dest" ]]; then
    printf '\n%s9-Ball for Mac is not released yet.%s See https://github.com/%s for news.\n\n' \
      "$C_YELLOW" "$C_RESET" "$NINEBALL_REPO"
    return 0
  fi
  run_with_args "$dest"
}

main() {
  parse_args "$@"
  check_host
  [[ -n "$CHOICE" ]] || ask_choice
  case "$CHOICE" in
    1) run_trial ;;
    2) run_paid ;;
    3) run_glass ;;
    4) run_nineball ;;
    *) die "Option must be 1, 2, 3 or 4 (got: $CHOICE)." ;;
  esac
}

main "$@"
