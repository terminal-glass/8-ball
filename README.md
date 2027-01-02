<a href="https://colorschat.com"><img align="right" width="205" src="F722C24A-F2A8-4492-B299-2580E8E460CD.jpeg" alt="A llama and an 8-ball at the pool table"></a>

# 8-Ball by ColorsChat

**Which local AI models will run on my computer?**

Check your computer before downloading a model. 8-Ball shows the download size, an estimated rating and the reason for it. You can also time a short reply from a model you already have.

Free to use. The scan works offline, requires no account and sends no results to ColorsChat.

## Pick your download

Use [Python 3.10 or newer](https://www.python.org/downloads/) with SQLite. Extract the whole ZIP, open a terminal inside the extracted folder and run the command in your row. The installer runs the first scan for you.

| Computer | Download | Command |
| --- | --- | --- |
| Windows, PowerShell | [Windows ZIP](https://raw.githubusercontent.com/colorschat/8-ball/main/install/contact-8-ball/downloads/8-Ball-windows.zip) | `.\install-windows.cmd` |
| Mac, Intel or Apple silicon | [macOS ZIP](https://raw.githubusercontent.com/colorschat/8-ball/main/install/contact-8-ball/downloads/8-Ball-macos.zip) | `sh install-macos.command` |
| Linux | [Linux ZIP](https://raw.githubusercontent.com/colorschat/8-ball/main/install/contact-8-ball/downloads/8-Ball-linux.zip) | `sh install-linux.sh` |
| Chromebook, Intel or AMD | [Chromebook AMD64 ZIP](https://raw.githubusercontent.com/colorschat/8-ball/main/install/contact-8-ball/downloads/8-Ball-chromebook-amd64.zip) | `sh install-chromebook-amd64.sh` |
| Chromebook, ARM | [Chromebook ARM64 ZIP](https://raw.githubusercontent.com/colorschat/8-ball/main/install/contact-8-ball/downloads/8-Ball-chromebook-arm64.zip) | `sh install-chromebook-arm64.sh` |

On a Chromebook, use the Linux development environment. Run `uname -m` there. Choose AMD64 for `x86_64` or ARM64 for `aarch64`. The scan sees the resources available to Linux inside ChromeOS.

[Checksums](install/contact-8-ball/downloads/SHA256SUMS) · [Terminal guide](install/contact-8-ball/) · [Community results](reports/contact-8-ball/) · [ColorsChat.com](https://colorschat.com)

## Read your results

| Rating | What to expect |
| --- | --- |
| **Jets** | Likely fast. Try this first. |
| **Compatible** | Likely usable on this computer. |
| **Overnight** | May run slowly or leave little free memory. |
| **Heartbeat** | The fit is uncertain. Read the reason for missing information or a resource limit. |

Try a family search from the extracted folder with `python3 -I -B contact8.py scan --find qwen3`. On Windows use `py -3 -I -B .\contact8.py scan --find qwen3`.

The estimates use available memory, processor capacity, free disk space and supported graphics information. Background apps and context length can change real performance. The optional `test` command checks a local Ollama model without downloading anything.

**Want to chat with local AI?** Explore [ColorsChat](https://colorschat.com). The terminal tool works independently.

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
