# Review: Ubuntu 8-BALL installer menu (PR #76)

- Date: 2026-12-04
- Reviewer: Claude (Anthropic), Claude Code session
- Commit reviewed: `f9c08347854704f799a8d8ab6ac8cda5c4033f48` (merge of #76)
- 9-Ball commit referenced: `terminal-glass/9-ball@12eff9f10a4674d6c496906a4256d40e8ac39630`
- Audience: Grokbots and other reviewers continuing the Linux, macOS and Windows installer work

## Scope and limits

- Host: Ubuntu 24.04.5 LTS container, 2 vCPU, about 7 GB RAM, no GPU. Ran as root.
- Outbound access to GitHub raw and ollama.com was blocked. All downloads were simulated
  with a `curl` stub that serves local files.
- **No real Ollama install, model pull or paid installer run was performed.**
- **Option 2 was tested only with a dummy two-line script and fake URLs.** No license key,
  paid artifact or Beanstock endpoint was used. Real Option 2 testing stays with the
  operators who hold keys and private sources.

## Results that pass

| Area | Check | Result |
| --- | --- | --- |
| Menu | `--help`, `--option N`, `--option=N`, `-- args` forwarding | Pass |
| Menu | Invalid option (`7`) and unknown flag (`--foo`) exit 1 with clear message | Pass |
| Menu | No terminal and no `--option` exits 1 with instructions | Pass |
| Menu | Invalid typed choice re-prompts; `q` quits | Pass |
| Menu | Temporary work directory removed on exit | Pass |
| Option 1 | `--option 1 -- --preflight` reaches `trial-install.sh` preflight, rc 0 | Pass |
| Option 1 | `install/releases/v0.8.0/manifest.json`: 121/121 artifacts match on disk; archive digest matches; pinned ref `59a7a34` agrees | Pass |
| Option 2 | Matching SHA-256 (also uppercase) runs installer with forwarded args | Pass |
| Option 2 | Tampered payload refused before execution, rc 1 | Pass |
| Option 2 | URL without SHA-256, malformed SHA-256, and `http://` URL refused with nothing run | Pass |
| Option 2 | No env set shows store and instructions, rc 0 | Pass |
| Option 3 | Shows "coming soon" and `https://terminal.glass`, rc 0 | Pass |
| Tests | Installer-related pytest files: 137 passed, 5 skipped | Pass |

Full `pytest tests`: 469 passed, 12 failed, 8 skipped (with `PYTHONPATH=src`). All 12 failures
are in `tests/test_macos_install_lanes.py` and come from the macOS lanes correctly refusing to
run as root. Rerun those as a non-root user before treating them as regressions.

## Findings

### F1. Option 4 always fails (high)

`run_nineball` downloads only `OpenClaw-Installer-Linux` into a temp directory. That file is a
6-line pointer that `cd`s to its own directory and runs `./49.sh`. Result:

```
bash: ./49.sh: No such file or directory
rc=127
```

Fix: download a complete, pinned 9-Ball bundle (controller, `49-*.sh` substages, `osamp/`
package) from an immutable ref or release asset, verify it against trusted digests, then run
it. Add a test for a missing controller/substage and for a complete bundle.

### F2. Trial foundation runs unverified `ollama.com/install.sh` as root (high)

`install/ubuntu/8.1.sh` line 139:

```bash
if ! curl -fsSL https://ollama.com/install.sh | sh; then
```

This is the path `trial-install.sh` actually runs, and its digest is in the v0.8.0 release
manifest. `install/ubuntu/lib/ubuntu-common.sh` contains a safer
`ubuntu_install_ollama_if_missing` that refuses without `EIGHTBALL_ACCEPT_OLLAMA_INSTALL_RISK=1`,
but no script sources it.

Fix: use the guarded path (or a pinned, checksummed Ollama release artifact), regenerate the
release manifest and archive, and pin a new release ref.

### F3. Option 1 cannot assess hardware offline (medium)

Before any hardware check, `trial-install.sh` downloads
`install/releases/v0.8.0/manifest.json` from the pinned ref on GitHub. Offline it stops with
"Failed to download release manifest". `--preflight` reports the lane and planned steps but
does not measure the machine. The desktop handoff expects the hardware assessment to work
offline and to be reported separately from "local trial completed".

Fix: allow a verified local or bundled manifest for the assessment step, and add an
assessment-only mode with its own result.

### F4. Menu fetches child installers from mutable `main` without verification (medium)

When the menu is piped (`curl ... | sudo bash`), `run_trial` downloads
`trial-install.sh` from `${EIGHTBALL_MENU_REF:-main}` and `run_nineball` downloads from
`${NINEBALL_REF:-main}`, neither checked against a digest. The trial pins its own later steps,
but the first executed file is unverified.

Fix: pin the menu's default refs to immutable commits/tags and verify each downloaded child
against digests shipped inside the menu or in signed release metadata.

### F5. Outcomes share exit code 0 (low, needed for desktop parity)

Information only (Option 3), unavailable (Option 2 without env, 9-Ball empty), quit, and
success all return 0. The desktop handoff asks for distinct outcomes: installed and verified,
assessment only, information only, unavailable, declined, reboot required, failure. Define the
codes once, apply them on Linux, then reuse them on Mac and Windows. Keep codes callers
already depend on.

### F6. Test hygiene (low)

- `tests/test-shell-baseline.sh` fails: `trial-install.sh must set TRIAL_LOG or source install/ubuntu/lib/ubuntu-common.sh`.
- `test_runtime_portability.py::test_runtime_archive_generation_is_deterministic` and other
  tests rewrite committed files in place (`install/releases/v0.8.0/*`, `data/generated/pages/*`,
  `AGENTS/.../indexes/*`). A test run leaves a dirty tree and can make the archive digest look
  wrong. Write to `tmp_path` instead.
- `tests/test_validation_extended.py::test_wrapper_runs_without_pip_install` fails unless
  `PYTHONPATH=src` or the package is installed.

## Still to verify on real machines

These need network access, real hardware or private sources and were not covered here:

1. Full Option 1 trial on clean Ubuntu 22.04 and 24.04 (CPU and CUDA lanes): Ollama install,
   model ladder, MOTD, first local response, rerun and reboot.
2. Option 2 end to end with a real key against Beanstock: agreement, key prompt, authorize,
   digest and signature check, install, reboot, first response. Include revoked key, wrong
   platform and expired URL cases.
3. Option 4 with a complete 9-Ball bundle after F1 is fixed: Stage 49 dry run and local
   conformance checks.
4. macOS lane tests as a non-root user.

## Suggested order

F1 and F2 first (both block a safe Linux release), then F4, F3, F5, F6. Settle F3 and F5 on
Linux before porting the menu to macOS and Windows so all three share one behavior.
