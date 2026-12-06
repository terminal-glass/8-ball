# 8-BALL Mac app: acceptance checklist

Record each result with the date, build number and the log file name from
`~/Library/Logs/8-BALL/`. "CI" rows are covered by `.github/workflows/mac-app.yml`
and their evidence is in that run's `evidence/` artifact.

## A. Automated (GitHub macOS runner, every PR)

| # | Check | Evidence file | Result |
| --- | --- | --- | --- |
| A1 | App and pkg build from source; runtimes match publisher checksums | `build.txt` | |
| A2 | Self-test of the built app passes (payload, `bash -n`, no Homebrew, bundled Python with SQLite FTS5, Node, npm, hardware observation without system python3, lane preflight, uninstall dry run) | `self-test-build.txt` | |
| A3 | `sudo installer -pkg` installs to /Applications | `install.txt` | |
| A4 | Self-test of the installed app passes | `self-test-installed.txt` | |
| A5 | Hardware detection: architecture, memory, free disk, macOS, first model | `hardware.json` | |
| A6 | Official Ollama download passes codesign and Gatekeeper; Team ID recorded | `verify-ollama.txt` | |
| A7 | Package signature and Gatekeeper status recorded | `package.txt` | |

## B. Automated, manual trigger ("Run workflow" with full_install)

| # | Check | Evidence file | Result |
| --- | --- | --- | --- |
| B1 | Option 1 end to end: Ollama installed, model chosen by memory, local answer PASSED | `option1.txt`, `option1-result.txt` | |
| B2 | Repeat install passes and reuses the installed model | `option1-repeat.txt` | |
| B3 | Uninstall removes the model, state, logs and the Ollama it installed | `uninstall.txt` | |

## C. MacBook Neo (clean, physical; final acceptance)

Do not change the Mac's existing marketing software, microphone settings or
account. Use a normal (admin) user account, as a buyer would.

| # | Step | Pass when | Result |
| --- | --- | --- | --- |
| C1 | Confirm no Homebrew: `/opt/homebrew` and `/usr/local/bin/brew` absent | absent before and after | |
| C2 | Download the notarized pkg in Safari and double-click it | Installer opens with no "unidentified developer" warning | |
| C3 | Open 8-BALL from Applications | Window shows the Mac's chip, memory, free disk, macOS version and first model | |
| C4 | Option 1 → Install | Ollama installs without Terminal; log ends with a PASSED model; no developer-tools popup appears at any point | |
| C5 | Restart the Mac, open Ollama, ask a question | A local answer arrives with Wi-Fi turned off | |
| C6 | Option 1 again | Finishes and keeps the same model | |
| C7 | Cut Wi-Fi during a model download, then "Try again" | Clear failure message, log kept, retry succeeds | |
| C8 | Option 2 with a wrong SHA-256 | Refused, nothing opened | |
| C9 | Option 2 with a test pkg from the paid team | Signature and Gatekeeper pass, Apple Installer opens; key is entered only in the paid installer | |
| C10 | Options 3 and 4 | Show "Coming soon" until their bundles are configured; once configured, OpenClaw answers through the local model | |
| C11 | Uninstall (with "Also remove Ollama") | Model, state, logs and Ollama removed; models the Mac had before remain | |
| C12 | 8 GB Mac (if available) | First model `qwen3:4b` or smaller passes | |

Sign-off: ______________________  Date: __________  Build: __________
