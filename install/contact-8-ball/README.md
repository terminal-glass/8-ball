# ColorsChat 8-Ball terminal guide

Find local AI models that fit your computer. You can run the first scan without installing Ollama, downloading any models or signing in. The terminal tool uses Python 3.10 or newer with SQLite and has no additional package dependencies.

## Install and scan

Choose [your platform ZIP](https://github.com/colorschat/8-ball#pick-your-download), extract all files and open a terminal in the folder containing `contact8.py`. Use the one command for your computer.

| Platform | Command |
| --- | --- |
| Windows PowerShell | `.\install-windows.cmd` |
| macOS | `sh install-macos.command` |
| Linux | `sh install-linux.sh` |
| Chromebook Linux, x86_64 | `sh install-chromebook-amd64.sh` |
| Chromebook Linux, aarch64 | `sh install-chromebook-arm64.sh` |

On ChromeOS, run `uname -m` in the Linux terminal to choose the right build. Move the extracted folder into Linux files. The scan measures the Linux environment, which can have less memory and disk space than the Chromebook itself.

Add `--check` to the installer command to check the platform and catalog without installing. Otherwise it copies four files and a platform label into `.colorschat/contact-8-ball` under your home folder. It then shows your first estimates and prints the command for later use. No administrator access is required. Reinstalling preserves your saved checks.

## Check your download

Compare the SHA-256 printed by your computer with the matching filename in the [published checksums](https://github.com/colorschat/8-ball/blob/main/install/contact-8-ball/downloads/SHA256SUMS). Run this from the folder containing the downloaded ZIP, before extracting it. If the values differ, download a fresh copy. A matching hash checks file integrity. It is not a publisher signature.

| Platform | Command |
| --- | --- |
| Windows PowerShell | `Get-FileHash .\8-Ball-windows.zip -Algorithm SHA256` |
| macOS | `shasum -a 256 8-Ball-macos.zip` |
| Linux | `sha256sum 8-Ball-linux.zip` |
| Chromebook Linux | `sha256sum 8-Ball-chromebook-amd64.zip` or `sha256sum 8-Ball-chromebook-arm64.zip` |

## Find a model

From the extracted folder on Linux, macOS or Chromebook, try these commands.

```sh
python3 -I -B contact8.py scan
python3 -I -B contact8.py scan --find qwen3 --limit 12
python3 -I -B contact8.py scan --find qwen3:1.7b --json
```

In Windows PowerShell, use the Python launcher. If only `python.exe` is available, replace `py -3` with `python`.

```powershell
py -3 -I -B .\contact8.py scan
py -3 -I -B .\contact8.py scan --find qwen3 --limit 12
py -3 -I -B .\contact8.py scan --find qwen3:1.7b --json
```

The first scan shows a shortlist. Search by exact tag, family or part of a name to explore the bundled catalog. The catalog date appears in the output. A newer tag may be missing.

- **Jets** means likely fast. **Compatible** means likely usable.
- **Overnight** means a run may be slow or memory may be tight. **Heartbeat** means uncertain or short on resources.
- Read the reason next to each estimate. Download size differs from runtime memory and required free disk space. Sizes use decimal GB. Disk space is measured on the home volume.
- 8-Ball checks available memory, logical CPUs and, where visible, free memory on a single NVIDIA GPU or Apple silicon Metal support. Shared memory is counted once. The scan may miss an accelerator or a runtime incompatibility.
- Closing other applications and scanning again can change the estimates. Large contexts and concurrent users can use substantially more memory.

## Try a model you have

If you already use Ollama locally, start it and choose an exact tag from `list`. Replace the example tag below with yours. Use the same Windows prefix as above in PowerShell.

```sh
python3 -I -B contact8.py list
python3 -I -B contact8.py scan --installed
python3 -I -B contact8.py test qwen3:1.7b
python3 -I -B contact8.py review
```

The model commands use a local Ollama-compatible service on `127.0.0.1`. If the default port 11434 refuses the connection, 8-Ball tries the ColorsChat port 11439. If both services run, select one explicitly by appending `--port 11439` or `--port 11434` to each command. An explicit port always stays fixed. The offline scan contacts neither port.

The test checks for a local text model, rejects remote and cloud-tagged models and never requests a download. Each probe uses a fixed counting prompt, a 2,048-token context and up to 32 generated tokens. It can load the model into memory. Run one check for a quick reply, or measure three consecutive replies for a more useful comparison.

```sh
python3 -I -B contact8.py test qwen3:1.7b --runs 3
python3 -I -B contact8.py scan --installed
```

8-Ball prints the original prediction and the median generation rate. A rate requires at least 16 generated tokens. Each run also shows elapsed time including model loading, which may make the first reply slower. These short samples do not predict long conversations or multiple users. To compare with a rating you saw earlier, supply it explicitly, for example `test qwen3:1.7b Compatible --runs 3`.

| Measured speed | Tier |
| --- | --- |
| At least 28 tokens/s | Jets |
| 10 to under 28 tokens/s | Compatible |
| Below 10 tokens/s | Overnight |

Heartbeat flags unresolved fit or insufficient resources. An inconclusive attempt creates no speed rating. A completed three-run test counts once. The next `scan --installed` can show its dated median beside the prediction for the same platform, hardware profile, local port, model tag and model digest. The original prediction and measured speed stay visible. A new load can get a lower estimate if an already loaded model is using memory. Low memory and format warnings still take priority. Rerun the test after changing the runtime or workload.

## Troubleshooting

- **Python missing** — Install [Python 3.10 or newer](https://www.python.org/downloads/) with SQLite, reopen your terminal and rerun the installer. On Windows, try `py -3 --version` or `python --version` first.
- **No matching tag** — Check `list` and the selected port. For a catalog search without a running model service, use `scan --find qwen3`.
- **Updating** — Extract a fresh ZIP into a new folder and rerun your installer. For an existing Git checkout, [update with Git](https://github.com/colorschat/8-ball#update-with-git).

## Keep results private or share counts

A timeout or inconclusive check creates no vote. If you observed an outcome yourself, record it with the original prediction. Use `worked` or `failed` and avoid counting the same attempt twice.

```sh
python3 -I -B contact8.py record qwen3:1.7b Compatible worked
python3 -I -B contact8.py review
python3 -I -B contact8.py export "$HOME/8ball-counts.csv"
```

Saved checks contain platform, tag, tier, method, outcome and optional generation rate. For a comparable three-run result the tool also saves a local model digest, date, port and non-identifying hardware characteristics. Prompts and replies are discarded. The tool makes no automatic submissions. The review separates confirmed probes from manually recorded outcomes. Sample precision and recall use Jets and Compatible as positive predictions of a reply. Voluntary reports cannot measure accuracy for everyone.

Export creates a new private CSV of grouped counts for recognized catalog tags. Use a new filename. Review it before sharing privately. Keep databases and private exports out of public issues. See the [community report](https://github.com/colorschat/8-ball/tree/main/reports/contact-8-ball).

To uninstall, remove only the `.colorschat/contact-8-ball` folder under your home directory and the extracted ZIP files. Save any results you want to keep first. Deleting that folder also deletes `checks.sqlite3`.

[Explore ColorsChat](https://colorschat.com) · [Source and issues](https://github.com/colorschat/8-ball) · [License](https://github.com/colorschat/8-ball/blob/main/LICENSE) · [Notices](https://github.com/colorschat/8-ball/blob/main/NOTICE) · [Terms](https://github.com/colorschat/8-ball/blob/main/LEGAL-AGREEMENT-v1.0.md)
