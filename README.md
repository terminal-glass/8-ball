<a href="https://colorschat.com"><img align="right" width="205" src="F722C24A-F2A8-4492-B299-2580E8E460CD.jpeg" alt="A llama and an 8-ball at the pool table"></a>

# 8-Ball by ColorsChat

**Which local AI models will run on my computer?**

**Check before you download.** See which models fit, how much space they need and what might slow them down. Already have a model? Time three replies and compare its speed with the prediction.

**Free · Offline scan · No account · No telemetry**

[Choose a download](#pick-your-download) · [Read the guide](install/contact-8-ball/) · [Update with Git](#update-with-git) · [Explore ColorsChat](https://colorschat.com)

## Pick your download

1. Choose one ZIP below. Each is under 150 KB and includes the model catalog. You need [Python 3.10 or newer](https://www.python.org/downloads/) with SQLite.
2. Extract all files. Open the folder that contains `START-HERE.txt` in Terminal or PowerShell.
3. Run the command in your row. It installs for your account and shows your first scan.

| Computer | Download | Command |
| --- | --- | --- |
| Windows, PowerShell | [Windows ZIP](https://raw.githubusercontent.com/colorschat/8-ball/main/install/contact-8-ball/downloads/8-Ball-windows.zip) | `.\install-windows.cmd` |
| Mac, Intel or Apple silicon | [macOS ZIP](https://raw.githubusercontent.com/colorschat/8-ball/main/install/contact-8-ball/downloads/8-Ball-macos.zip) | `sh install-macos.command` |
| Linux | [Linux ZIP](https://raw.githubusercontent.com/colorschat/8-ball/main/install/contact-8-ball/downloads/8-Ball-linux.zip) | `sh install-linux.sh` |
| Chromebook, Intel or AMD | [Chromebook AMD64 ZIP](https://raw.githubusercontent.com/colorschat/8-ball/main/install/contact-8-ball/downloads/8-Ball-chromebook-amd64.zip) | `sh install-chromebook-amd64.sh` |
| Chromebook, ARM | [Chromebook ARM64 ZIP](https://raw.githubusercontent.com/colorschat/8-ball/main/install/contact-8-ball/downloads/8-Ball-chromebook-arm64.zip) | `sh install-chromebook-arm64.sh` |

On a Chromebook, use the Linux development environment. Run `uname -m` there. Choose AMD64 for `x86_64` or ARM64 for `aarch64`. The scan sees the resources available to Linux inside ChromeOS.

[Check your download](install/contact-8-ball/#check-your-download) · [SHA-256 checksums](install/contact-8-ball/downloads/SHA256SUMS) · [Community results](reports/contact-8-ball/)

## Read your results

| Rating | What to expect | When measured |
| --- | --- | --- |
| **Jets** | Fast replies | At least 28 tokens/s |
| **Compatible** | Usable at a slower pace | 10 to under 28 tokens/s |
| **Overnight** | Allow extra time | Under 10 tokens/s |
| **Heartbeat** | Check the reason. Resources may be low or the format uncertain. | No speed implied |

A scan estimates fit from the resources available now. Background apps, model settings and other users can change performance. An offline estimate cannot prove that a model runs.

### Test an installed model

Have Ollama or ColorsChat running? From the extracted folder, use `list` first. Replace `qwen3:1.7b` below with one of your exact tags. The optional test loads that model and sends a short counting prompt locally.

```sh
python3 -I -B contact8.py list
python3 -I -B contact8.py test qwen3:1.7b --runs 3
python3 -I -B contact8.py scan --installed
```

On Windows, replace `python3` with `py -3` or `python`. If two services are running, append `--port 11439` to each command to select ColorsChat. See the [guide](install/contact-8-ball/#try-a-model-you-have) for how the median and the estimate compare.

**Prefer a point-and-click experience?** [Explore ColorsChat](https://colorschat.com) to chat with local models. The free terminal tool works on its own.

## Update with Git

For a regular ZIP install, extract a fresh copy and run the installer again. Your saved checks stay in your home folder.

Already use Git? A sparse checkout keeps the large profile tree out of your working folder. Run this once, then run your platform command from the table.

```sh
git clone --depth 1 --filter=blob:none --sparse https://github.com/colorschat/8-ball.git
cd 8-ball
git sparse-checkout set install/contact-8-ball
cd install/contact-8-ball
```

On later visits to that folder, run `git pull --ff-only` and your platform command again. Use `git pull --ff-only && sh install-linux.sh` on Linux or `git pull --ff-only && sh install-macos.command` on macOS. Git updates the checkout. The installer updates the copy in your home folder.

## Explore the project

The offline table is derived from the [public model catalog](data/normalized/) and [hardware profiles](profiles/). See the [ratings guide](docs/ratings.md) and [catalog promotion record](reports/catalog-promotion-receipt.md). Older [installer workflows](install/) include a separate [Ubuntu trial installer](https://raw.githubusercontent.com/terminal-glass/8-ball/main/install/ubuntu/trial-install.sh) that can install third-party software.

To rebuild the downloads from the repository root, run these commands in order.

```sh
python3 scripts/terminal_catalog.py
python3 scripts/build_terminal.py
python3 scripts/build_terminal.py --check
```

## License

8-Ball is licensed under the [Apache License 2.0](LICENSE). See [NOTICE](NOTICE) for copyright and third-party notices. Use of ColorsChat AI, Inc. software is subject to the [Software License, Acceptable Use and Terms of Sale](LEGAL-AGREEMENT-v1.0.md).
