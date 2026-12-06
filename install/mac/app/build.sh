#!/usr/bin/env bash
# build.sh - build 8-BALL.app and 8-BALL.pkg on a Mac (or a GitHub macOS runner).
#
#   bash install/mac/app/build.sh                 # this Mac's architecture
#   ARCH=x86_64 bash install/mac/app/build.sh     # Intel build
#
# Needs only what a macOS runner or Xcode command-line tools provide (swiftc,
# codesign, pkgbuild, productbuild). Buyers never need any of it.
#
# Optional signing (all from the environment; never committed):
#   APP_SIGN_IDENTITY      "Developer ID Application: ColorsChat AI, Inc. (TEAMID)"
#   PKG_SIGN_IDENTITY      "Developer ID Installer: ColorsChat AI, Inc. (TEAMID)"
#   NOTARY_KEYCHAIN_PROFILE   a notarytool keychain profile, or
#   NOTARY_APPLE_ID + NOTARY_TEAM_ID + NOTARY_PASSWORD (app-specific password)
# Without APP_SIGN_IDENTITY the app is ad-hoc signed: it runs on the build Mac
# and in CI, and other Macs ask the user to approve it (right-click > Open).
#
# Optional payload settings, written into Info.plist:
#   GLASS_BUNDLE_URL / GLASS_BUNDLE_SHA256        option 3 bundle
#   NINEBALL_BUNDLE_URL / NINEBALL_BUNDLE_SHA256  option 4 bundle
#   PAID_INSTALLER_TEAM_ID                        Team ID the option 2 .pkg must carry
#   OLLAMA_TEAM_ID                                Team ID Ollama.app must carry
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HERE}/../../.." && pwd)"
# shellcheck source=runtime.lock
source "${HERE}/runtime.lock"

ARCH="${ARCH:-$(uname -m)}"
case "$ARCH" in
  arm64) PBS_ARCH=aarch64; NODE_ARCH=arm64 ;;
  x86_64) PBS_ARCH=x86_64; NODE_ARCH=x64 ;;
  *) echo "Unsupported ARCH: $ARCH" >&2; exit 1 ;;
esac
VERSION="${APP_VERSION_OVERRIDE:-$APP_VERSION}"
BUILD_NUMBER="${BUILD_NUMBER:-$(date -u +%Y%m%d%H%M)}"
OUT="${OUT_DIR:-${REPO}/build/mac-${ARCH}}"
CACHE="${CACHE_DIR:-${REPO}/build/cache}"
APP="${OUT}/8-BALL.app"
PKG="${OUT}/8-BALL-${VERSION}-${ARCH}.pkg"

log() { printf '[build] %s\n' "$*"; }
die() { printf '[build] ERROR: %s\n' "$*" >&2; exit 1; }
[[ "$(uname -s)" == "Darwin" ]] || die "build.sh runs on macOS."

sha256() { shasum -a 256 "$1" | cut -d' ' -f1; }

# fetch URL DEST EXPECTED_SHA256
fetch_checked() {
  local url="$1" dest="$2" want="$3"
  if [[ ! -f "$dest" ]]; then
    log "downloading $url"
    curl -fsSL --proto '=https' --tlsv1.2 --retry 3 -o "${dest}.part" "$url"
    mv "${dest}.part" "$dest"
  fi
  local got
  got="$(sha256 "$dest")"
  [[ -n "$want" && "$got" == "$want" ]] || { rm -f "$dest"; die "checksum mismatch for $url (got $got, want ${want:-nothing})"; }
  log "checksum OK $(basename "$dest")"
}

rm -rf "$OUT"
mkdir -p "$OUT" "$CACHE"

# --- 1. Runtimes -----------------------------------------------------------------
PY_FILE="cpython-${PYTHON_VERSION}+${PBS_TAG}-${PBS_ARCH}-apple-darwin-install_only.tar.gz"
PY_BASE="https://github.com/astral-sh/python-build-standalone/releases/download/${PBS_TAG}"
curl -fsSL --proto '=https' --retry 3 -o "${CACHE}/pbs-${PBS_TAG}-SHA256SUMS" "${PY_BASE}/SHA256SUMS"
PY_SHA="$(awk -v f="$PY_FILE" '$2==f || $2=="*"f {print $1}' "${CACHE}/pbs-${PBS_TAG}-SHA256SUMS")"
fetch_checked "${PY_BASE}/${PY_FILE}" "${CACHE}/${PY_FILE}" "$PY_SHA"

NODE_FILE="node-v${NODE_VERSION}-darwin-${NODE_ARCH}.tar.gz"
NODE_BASE="https://nodejs.org/dist/v${NODE_VERSION}"
curl -fsSL --proto '=https' --retry 3 -o "${CACHE}/node-${NODE_VERSION}-SHASUMS256.txt" "${NODE_BASE}/SHASUMS256.txt"
NODE_SHA="$(awk -v f="$NODE_FILE" '$2==f {print $1}' "${CACHE}/node-${NODE_VERSION}-SHASUMS256.txt")"
fetch_checked "${NODE_BASE}/${NODE_FILE}" "${CACHE}/${NODE_FILE}" "$NODE_SHA"

# --- 2. App bundle -----------------------------------------------------------------
log "assembling ${APP}"
mkdir -p "${APP}/Contents/MacOS" "${APP}/Contents/Resources/runtime" "${APP}/Contents/Resources/payload"
RES="${APP}/Contents/Resources"

tar -xzf "${CACHE}/${PY_FILE}" -C "${RES}/runtime"            # -> runtime/python
mkdir -p "${RES}/runtime/node"
tar -xzf "${CACHE}/${NODE_FILE}" -C "${RES}/runtime/node" --strip-components 1
# Trim what nobody runs: headers, docs, Python's test suite.
rm -rf "${RES}/runtime/node/include" "${RES}/runtime/node/share" \
       "${RES}/runtime/python/include" "${RES}/runtime/python/share" \
       "${RES}/runtime/python/lib/python"*/test "${RES}/runtime/python/lib/python"*/idlelib \
       "${RES}/runtime/python/lib/python"*/tkinter "${RES}/runtime/python/lib/python"*/turtledemo
find "${RES}/runtime/python" -name '__pycache__' -type d -prune -exec rm -rf {} +

# Installer scripts: copied as-is from this repo, same relative layout.
P="${RES}/payload"
mkdir -p "${P}/install" "${P}/scripts"
cp -R "${REPO}/install/mac" "${P}/install/mac"
rm -rf "${P}/install/mac/app"
cp -R "${REPO}/install/shared" "${P}/install/shared"
cp "${REPO}/scripts/macos-observe-host.sh" "${P}/scripts/"
cp "${REPO}/LEGAL-AGREEMENT-v1.0.md" "${REPO}/LICENSE" "${REPO}/NOTICE" "${P}/"
find "${P}" -name '*.sh' -exec chmod 755 {} +

# Info.plist with this build's version and settings.
cp "${HERE}/Info.plist" "${APP}/Contents/Info.plist"
PL="${APP}/Contents/Info.plist"
plutil -replace CFBundleShortVersionString -string "$VERSION" "$PL"
plutil -replace CFBundleVersion -string "$BUILD_NUMBER" "$PL"
plutil -replace EightBallGlassBundleURL -string "${GLASS_BUNDLE_URL:-}" "$PL"
plutil -replace EightBallGlassBundleSHA256 -string "${GLASS_BUNDLE_SHA256:-}" "$PL"
plutil -replace EightBallNineBallBundleURL -string "${NINEBALL_BUNDLE_URL:-}" "$PL"
plutil -replace EightBallNineBallBundleSHA256 -string "${NINEBALL_BUNDLE_SHA256:-}" "$PL"
plutil -replace EightBallPaidInstallerTeamID -string "${PAID_INSTALLER_TEAM_ID:-}" "$PL"
plutil -replace EightBallOllamaTeamID -string "${OLLAMA_TEAM_ID:-}" "$PL"
plutil -lint "$PL" >/dev/null

# --- 3. Compile ----------------------------------------------------------------------
log "compiling Swift for ${ARCH}"
xcrun swiftc -O -parse-as-library \
  -target "${ARCH}-apple-macos14.0" \
  -sdk "$(xcrun --sdk macosx --show-sdk-path)" \
  -o "${APP}/Contents/MacOS/8-BALL" \
  "${HERE}"/Sources/*.swift

# --- 4. Sign -------------------------------------------------------------------------
is_macho() { local t; t="$(file -b "$1" 2>/dev/null || true)"; [[ "$t" == *Mach-O* ]]; }
sign() { # sign FILE [ENTITLEMENTS]
  local f="$1" ent="${2:-}"
  if [[ -n "${APP_SIGN_IDENTITY:-}" ]]; then
    codesign --force --timestamp --options runtime ${ent:+--entitlements "$ent"} --sign "$APP_SIGN_IDENTITY" "$f"
  else
    codesign --force --sign - "$f"
  fi
}
log "signing ${APP_SIGN_IDENTITY:-ad-hoc}"
count=0
while IFS= read -r -d '' f; do
  is_macho "$f" || continue
  case "$f" in
    */runtime/node/bin/node) sign "$f" "${HERE}/node.entitlements" ;;
    */runtime/python/bin/python3*) sign "$f" "${HERE}/python.entitlements" ;;
    *) sign "$f" ;;
  esac
  count=$((count + 1))
done < <(find "${RES}/runtime" -type f -print0)
log "signed ${count} runtime binaries"
# python-build-standalone links most modules into libpython, so the count is
# small; what matters is that node, python and libpython are all signed.
for f in "${RES}/runtime/node/bin/node" "${RES}/runtime/python/bin/python3" "${RES}/runtime/python/lib/libpython"*.dylib; do
  codesign --verify --strict "$f" || die "runtime binary is not signed: $f"
done
# python-build-standalone links most modules into libpython, so the count is
# small; what matters is that node, python and libpython are all signed.
for f in "${RES}/runtime/node/bin/node" "${RES}/runtime/python/bin/python3" "${RES}/runtime/python/lib/libpython"*.dylib; do
  codesign --verify --strict "$f" || die "runtime binary is not signed: $f"
done
sign "${APP}" "${HERE}/app.entitlements"
codesign --verify --deep --strict "${APP}"
log "app signature verified"

# --- 5. Package ----------------------------------------------------------------------
COMP="${OUT}/component.plist"
mkdir -p "${OUT}/approot"
ditto "${APP}" "${OUT}/approot/8-BALL.app"
pkgbuild --analyze --root "${OUT}/approot" "$COMP"
plutil -replace 0.BundleIsRelocatable -bool NO "$COMP"
pkgbuild --root "${OUT}/approot" --component-plist "$COMP" \
  --identifier com.colorschat.eightball.pkg --version "$VERSION" \
  --install-location /Applications "${OUT}/component.pkg"
if [[ -n "${PKG_SIGN_IDENTITY:-}" ]]; then
  productbuild --package "${OUT}/component.pkg" --sign "$PKG_SIGN_IDENTITY" --timestamp "$PKG"
else
  productbuild --package "${OUT}/component.pkg" "$PKG"
fi
rm -rf "${OUT}/approot" "${OUT}/component.pkg" "$COMP"
log "package ${PKG}"

# --- 6. Notarize (only with credentials) ---------------------------------------------------
if [[ -n "${PKG_SIGN_IDENTITY:-}" ]]; then
  if [[ -n "${NOTARY_KEYCHAIN_PROFILE:-}" ]]; then
    xcrun notarytool submit "$PKG" --keychain-profile "$NOTARY_KEYCHAIN_PROFILE" --wait
  elif [[ -n "${NOTARY_APPLE_ID:-}" && -n "${NOTARY_TEAM_ID:-}" && -n "${NOTARY_PASSWORD:-}" ]]; then
    xcrun notarytool submit "$PKG" --apple-id "$NOTARY_APPLE_ID" --team-id "$NOTARY_TEAM_ID" \
      --password "$NOTARY_PASSWORD" --wait
  else
    log "no notary credentials: package is signed but not notarized"
  fi
  if [[ -n "${NOTARY_KEYCHAIN_PROFILE:-}${NOTARY_PASSWORD:-}" ]]; then
    xcrun stapler staple "$PKG"
    spctl --assess --type install -v "$PKG"
  fi
fi

(cd "$OUT" && shasum -a 256 "$(basename "$PKG")" >"$(basename "$PKG").sha256")
log "done: $(cat "${PKG}.sha256")"
