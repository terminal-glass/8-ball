# Public 8-Ball installers

Start with the [free ColorsChat terminal downloads](../README.md#pick-your-download) for Windows, macOS, Linux and both Chromebook architectures. The scan runs offline without installing models.

## Earlier trial installers

These are the **public, free/trial** Terminal.Glass 8-BALL installer scripts. Each
profile directory contains a self-contained copy of the same script set so platform-
specific and GPU-optimized flows can diverge later without cross-contamination.

## Profile directories

| Path | Intended target |
| --- | --- |
| `install/ubuntu/` | Ubuntu/Debian Linux (validated trial path) |
| `install/mac/` | macOS lanes, the Terminal menu (`8ball.sh`) and the native app (`app/`: Swift app, `build.sh`, `ACCEPTANCE.md`; contract in `docs/mac-installer-interface.md`) |
| `install/windows/` | Windows / WSL (placeholder copy for future profile work) |
| `install/cloud/aws-lightsail/` | AWS Lightsail instances |
| `install/cloud/digitalocean-droplet/` | DigitalOcean droplets |

Each profile folder contains:

```text
trial-install.sh
8.1.sh
8.2.sh
8.3.sh
assets/first-MOTD.txt
```

Scripts are duplicated per profile today. Customize a profile by editing only that
folder's copies.

## Catalog source of truth

Model and deployment metadata comes from the committed catalog manifest:

```text
data/generated/pages/install-manifest.json
```

`8.2.sh` walks up from its profile directory to locate the repository root and reads
that manifest. Override explicitly when needed:

```bash
export EIGHTBALL_MANIFEST=/path/to/install-manifest.json
```

See `docs/install-manifest-contract.md` for the lookup contract:

```text
manifest.models[model_id].deployments[deployment_type_id]
```

Regenerate after catalog changes:

```bash
python3 -m eight_ball generate
```

## Public / fork-friendly scope

- No Passport, Stripe, S3, or license-activation logic
- No private OpenWebUI or commercial Ollama deployment bundles
- No customer records, fulfillment, or paid entitlement checks
- No secrets or live commercial license endpoints

## What stays in the private installer repository

Paid and commercial install work remains **outside** this public catalog repo:

- Paid packaging and release bundles
- Passport activation and entitlement checks
- Private S3 release artifacts
- Customer install flow and fulfillment
- Commercial OpenWebUI / Ollama deployment assets
- RecordsCore, Stripe, and license-specific automation

## Installer menu (Ubuntu)

`install/ubuntu/8ball.sh` shows the four 8-BALL options and runs the one you pick:

1. Hardware test and free trial: runs `trial-install.sh` below. No license needed.
2. ColorsChat AI, paid license: downloads the paid installer from the link in
   `COLORSCHAT_INSTALLER_URL`, and runs it only if it matches the required `COLORSCHAT_INSTALLER_SHA256` from the purchase email. A link without a valid checksum is refused before anything is downloaded.
   That installer handles the agreement and license key; this repo holds no license logic.
   Without a link, the menu points to https://colors.chat.
3. Terminal Glass agent: coming soon.
4. 9-Ball: runs the Linux installer from `terminal-glass/9-ball`, or says it isn't
   released yet.

```bash
curl -fsSL https://raw.githubusercontent.com/terminal-glass/8-ball/main/install/ubuntu/8ball.sh | sudo bash
sudo ./8ball.sh --option 1 -- --model qwen3:0.6b   # skip the menu, pass options on
```

## Quick start (Ubuntu)

```bash
curl -fsSL https://raw.githubusercontent.com/terminal-glass/8-ball/main/install/ubuntu/trial-install.sh -o trial-install.sh
sudo bash trial-install.sh
```

Or pipe directly:

```bash
curl -fsSL https://raw.githubusercontent.com/terminal-glass/8-ball/main/install/ubuntu/trial-install.sh | sudo bash
```

From a repository checkout:

```bash
cd install/ubuntu
sudo ./trial-install.sh
```

Optional flags:

```bash
sudo ./trial-install.sh --model qwen3:0.6b
sudo ./trial-install.sh --no-motd
sudo ./trial-install.sh --manifest ../../data/generated/pages/install-manifest.json
```

## Validation

```bash
bash -n install/ubuntu/trial-install.sh install/ubuntu/8.1.sh install/ubuntu/8.2.sh install/ubuntu/8.3.sh
bash tests/test-shell-baseline.sh
bash -n install/ubuntu/cpu/8.1.sh install/ubuntu/cpu/8.2.sh install/ubuntu/cpu/8.3.sh
bash -n install/*/*.sh install/cloud/*/*.sh
shellcheck install/ubuntu/*.sh   # when shellcheck is available
```

## Support contact (public trial only)

The `remember` helper points users to `8ball@terminal.glass` for upgrade questions.
It does not activate paid features from this repository.
