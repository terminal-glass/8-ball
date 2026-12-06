# 8-BALL Mac installer: interface contract (v1)

Audience: the private paid-installer team (Grokbots, Passport-11) and anyone
changing `install/mac/app`. This file describes **interfaces only**. It holds no
license logic, keys, endpoints or proprietary code, and none may be added to
this public repository.

## 1. What the public app is

`8-BALL.app` (bundle id `com.colorschat.eightball`), shipped as a signed,
notarized `8-BALL-<version>-arm64.pkg` that installs to `/Applications`.
It needs no Homebrew, Docker, Xcode tools or Terminal on the buyer's Mac. It
carries:

| Part | Where in the bundle | Source |
| --- | --- | --- |
| Menu and lane scripts (options 1, 3, 4) | `Contents/Resources/payload/install/mac/` | this repo, copied unchanged |
| Python runtime | `Contents/Resources/runtime/python/` | python-build-standalone, pinned in `runtime.lock` |
| Node runtime (for OpenClaw) | `Contents/Resources/runtime/node/` | nodejs.org, pinned in `runtime.lock` |
| Ollama | not bundled | downloaded at install time from ollama.com, accepted only if `codesign --verify --deep --strict` and Gatekeeper (`spctl`) pass, and the Team ID matches Ollama's (`3MU9H2V9Y9`, overridable with `OLLAMA_TEAM_ID`) |

## 2. Environment every script receives from the app

| Variable | Value |
| --- | --- |
| `PATH` | bundled python/bin, bundled node/bin, Ollama.app's CLI folder, system folders. No `/usr/local` or `/opt/homebrew`. |
| `EIGHTBALL_PYTHON` | bundled `python3` (scripts must use this, never bare `python3`) |
| `EIGHTBALL_NODE`, `EIGHTBALL_NPM` | bundled `node` and `npm` |
| `EIGHTBALL_RUNTIME_DIR` | the bundled `runtime/` folder |
| `NPM_CONFIG_PREFIX` | `~/.8ball-node` (global npm installs stay in the user's home) |
| `EIGHTBALL_INSTALL_OLLAMA=1` | 8.1 may download and install the verified Ollama app |
| `EIGHTBALL_GUI=1` | no terminal: scripts must not read `/dev/tty`; a prompt that can't be answered must fail closed with a clear message |
| `GLASS_BUNDLE_URL/SHA256`, `NINEBALL_BUNDLE_URL/SHA256` | set only when the build configured them (option 3/4 become available) |

State lives in `~/Library/Application Support/8-BALL/`, logs in
`~/Library/Logs/8-BALL/` (one file per run, mode 0600).

## 3. Option 2 (paid) hand-off: the contract with the private repo

The public app never sees or sends a license key. It hands off to a separate,
signed paid installer.

**The paid side delivers:**

1. A flat installer package `ColorsChat-AI-<version>.pkg`, signed with a
   **Developer ID Installer** certificate and **notarized + stapled**.
2. An HTTPS download link to it and its lowercase SHA-256, in the purchase
   email or the buyer's account page.
3. Optionally, a link `eightball://paid?url=<urlencoded https link>&sha256=<hex>`.
   Clicking it opens 8-BALL with both fields filled in. The buyer still presses
   "Verify and open"; nothing runs on the link alone.
4. The Team ID that signs it, given to this repo's build as the
   `PAID_INSTALLER_TEAM_ID` repository variable, so the app pins it.

**The public app does, in order (any failure stops; nothing is opened):**

1. Accepts only `https://…/*.pkg` and a 64-character hex SHA-256.
2. Downloads to a private temp folder and checks the SHA-256.
3. `pkgutil --check-signature`: must be a Developer ID Installer signature, and
   carry `(PAID_INSTALLER_TEAM_ID)` when that is set.
4. `spctl --assess --type install`: Gatekeeper must accept it (notarized).
5. Opens it in Apple's Installer.

**Activation belongs to the paid package** (its own app or first-run window):
taking the key, sending it over HTTPS to the licensing API without logging it,
reporting OS and architecture, receiving a short-lived link to the matching
private package, and checking that package's signature and SHA-256. The public
app does not take part, so a fault there can't leak a key through this repo.

**Free vs commercial agent:** option 3 installs the *TerminalGlass Freeware
8-ball Agent*. *Agent-8* is the commercial agent, unlocked only through the paid
path. The public app never enables Agent-8 features.

## 4. Option 3 and 4 bundles

`8ball.sh` already downloads a `.tar.gz` bundle, requires its SHA-256, refuses
absolute or `..` paths, and runs the bundle's Mac entry (`install-mac.sh`; for
9-Ball also `install.sh` or `OpenClaw-Installer-Mac`). A bundle built for the app must:

- use `EIGHTBALL_PYTHON`, `EIGHTBALL_NODE`/`EIGHTBALL_NPM` and the Ollama the app
  installed, and never call Homebrew;
- install OpenClaw with the bundled npm into `NPM_CONFIG_PREFIX` (Node ≥ 24.16 is bundled);
- write only under the user's home and `~/Library`;
- exit non-zero with a one-line reason on failure.

Until a bundle meets this, its build variable stays empty and the option shows
"Coming soon to Mac".

## 5. Command-line modes (CI and support)

```
/Applications/8-BALL.app/Contents/MacOS/8-BALL --self-test
/Applications/8-BALL.app/Contents/MacOS/8-BALL --hardware
/Applications/8-BALL.app/Contents/MacOS/8-BALL --verify-ollama
/Applications/8-BALL.app/Contents/MacOS/8-BALL --run-option 1|3|4
/Applications/8-BALL.app/Contents/MacOS/8-BALL --uninstall [--remove-ollama] [--dry-run]
```

## 6. Signing and notarization

`install/mac/app/build.sh` signs every Mach-O file in the runtimes and the app
with the hardened runtime and a timestamp (Node gets JIT entitlements), builds a
non-relocatable component package, signs it with productbuild, submits it with
`notarytool --wait` and staples it. All credentials come from GitHub secrets
(see `.github/workflows/mac-app.yml`). Without them the build is ad-hoc signed.
