<div align="center">

# ftpless

**Upload files to your server over SSH when FTP is unavailable**

![Python](https://img.shields.io/badge/Python-3.9+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-macOS_%7C_Linux_%7C_Windows-4E5D6C?style=for-the-badge)
![Dependencies](https://img.shields.io/badge/Dependencies-None-2D3748?style=for-the-badge)
![License](https://img.shields.io/badge/License-MIT-3DA639?style=for-the-badge)

</div>

---

## 📖 Overview

Upload files to a server over SSH (rsync / scp) when FTP is not available.

If your hosting provider's FTP or web file manager is down for maintenance, you can still upload as long as you can connect over SSH. Use the interactive menu or the command line.

[日本語](README.md)

- OS: macOS / Linux / Windows / WSL / BSD
- Requirements: Python 3.9+, OpenSSH client (ssh / scp). rsync is optional
- No dependencies (standard library only; colors if `rich` is installed)
- Nothing to install on the server

The interactive menu is in Japanese. The command line works the same for everyone.

## Install

macOS / Linux / WSL / BSD:

```sh
curl -fsSL https://raw.githubusercontent.com/JP-WHack/ftpless/main/install.sh | sh
```

Windows (PowerShell):

```powershell
irm https://raw.githubusercontent.com/JP-WHack/ftpless/main/install.ps1 | iex
```

Without installing:

```sh
git clone https://github.com/JP-WHack/ftpless.git
cd ftpless
sh ftpless            # macOS / Linux / WSL / BSD
ftpless.cmd           # Windows
```

## Command line

```sh
ftpless                           # interactive menu
ftpless test                      # connection test
ftpless dry-run ./dist            # show what would be uploaded
ftpless upload ./dist -y          # upload without prompting
ftpless upload ./site --host example.com -p 2222 -u alice \
    -i ~/.ssh/id_ed25519 --to public_html/ --mkdir -y
ftpless config                    # show config location and contents
```

Precedence: flags, then environment variables, then the config file. Flags and environment variables are never saved.

| Flag | Env var | Meaning |
|---|---|---|
| `--host` | `FTPLESS_HOST` | host |
| `-p`, `--port` | `FTPLESS_PORT` | port |
| `-u`, `--user` | `FTPLESS_USER` | user |
| `-i`, `--key` | `FTPLESS_KEY` | private key (default: ssh-agent / default keys) |
| `-t`, `--to` | `FTPLESS_REMOTE_DIR` | remote directory, absolute or relative to the remote home |
| `--base` | `FTPLESS_BASE` | allowed upload root (default: remote home) |
| `-m`, `--method` | `FTPLESS_METHOD` | `auto` / `rsync` / `scp` |
| `--mkdir` | | create the remote directory if missing |
| `-y`, `--yes` | | no confirmation (required when not on a terminal) |
| `--plain` | `NO_COLOR` | no colors |
| `--config-dir` | `FTPLESS_CONFIG_DIR` | settings and history location |
| | `FTPLESS_SCP_LEGACY=1` | use the legacy SCP protocol (`scp -O`) for servers without SFTP |

Exit codes: `0` success, `1` failure, `2` missing settings or bad arguments, `130` interrupted.

## Behavior

- A folder source uploads the folder's contents. Hidden files such as `.htaccess` are included.
- Existing files are overwritten. Files that exist only on the server are never deleted (no `--delete`).
- Host key checking is never disabled. Uploads are limited to the allowed root.
- Private key contents and passwords are never stored.

## Config

`~/.config/ftpless/` on macOS / Linux (`$XDG_CONFIG_HOME` is honored), `%APPDATA%\ftpless\` on Windows.

## Uninstall

```sh
sh ~/.local/share/ftpless/uninstall.sh            # --purge also removes settings
```

```powershell
& "$env:LOCALAPPDATA\ftpless\uninstall.ps1"       # -Purge also removes settings
```

## License

MIT

---

<div align="center">
  <sub><i>No FTP? SSH is enough.</i></sub><br>
  <sub>© 2026 <a href="https://github.com/JP-WHack">JP-WHack</a></sub>
</div>
