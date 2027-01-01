# Contact 8-Ball terminal checks

Compare the prediction you saw with a local model's actual reply. Use a computer with Python 3.10 or newer. Download and extract the [repository ZIP](https://github.com/colorschat/8-ball/archive/refs/heads/main.zip) or clone the repository. Keep the files together. Open a terminal at the repository root.

## Install for your user account

| Platform | Command |
|---|---|
| Linux | `sh install/contact-8-ball/install-linux.sh` |
| macOS | `sh install/contact-8-ball/install-macos.command` |
| Windows PowerShell | `.\install\contact-8-ball\install-windows.cmd` |
| Chromebook Linux, x86_64 | `sh install/contact-8-ball/install-chromebook-amd64.sh` |
| Chromebook Linux, aarch64 | `sh install/contact-8-ball/install-chromebook-arm64.sh` |

Chromebook users can run `uname -m` in the Linux terminal. Both Chromebook installers use native Python. Add `--check` to check the target without writing files. The installer copies one standard-library Python program into your home directory and records the selected platform. No administrator access, extra packages, model downloads or automatic uploads are needed. Reinstalling preserves the results database.

## Run a check

Use the command printed by the installer. These examples use a POSIX terminal. In Windows PowerShell, replace `python3 "$tool"` with `py -3 "$HOME\.colorschat\contact-8-ball\contact8.py"`.

```sh
tool="$HOME/.colorschat/contact-8-ball/contact8.py"
python3 "$tool" list
python3 "$tool" test qwen3:1.7b Compatible
python3 "$tool" review
```

Substitute an exact tag from your list and its actual rating. **Compatible** above is an example. The choices are **Jets**, **Compatible**, **Overnight** and **Heartbeat**. A reply, even a slow one, counts as worked. The checker uses the rating you supply. It does not generate a replacement rating.

- **list** contacts only the Ollama-compatible runtime on 127.0.0.1, port 11434. For a private local runtime, append `--port 11439` to list and test, or supply the port in use.
- **test** checks that the selected tag is installed, excludes known remote models and checks for text completion support. It sends one fixed “Reply with OK.” prompt using 2,048 context and a 32-token generation limit. This can load the model and use RAM. Choose an idle machine and a trusted local runtime. No response text is stored. An available generation rate excludes loading and prompt processing.
- **record** lets you report what happened during your own actual attempt. For example, use `python3 "$tool" record qwen3:1.7b Compatible failed` for a confirmed failure. Use `worked` for success. Record an attempt once. Do not count a timeout, a stopped runtime or a blank short generation as proof of incompatibility.
- **review** separates automatic replies from manual observations and highlights possible prediction errors. Probe results establish a visible reply only. They cannot establish speed class or correctness.

## Where the results go

Local results are stored in `~/.colorschat/contact-8-ball/checks.sqlite3` under your account. Each row contains the selected platform, model tag, supplied tier, method, outcome and optional generation rate. The terminal tool has no upload function. Removing the directory also removes your local results, so export first if you need them.

To make a private, grouped CSV for review, run the following from the repository root. Use a new filename outside your checkout.

```sh
python3 "$tool" export profiles/ratings.jsonl "$HOME/8ball-counts.csv"
```

Only tags present in the local public catalog are included. Check the file before sharing it privately with a reviewer. It may include small groups. Never attach raw databases or private exports to public issues. See the [public report and reviewer instructions](../../reports/contact-8-ball/).
