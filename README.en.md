# ftpless

> Upload to your server over SSH when FTP is down — zero dependencies.

`Python 3.9+`&nbsp;&nbsp;`Zero dependencies`&nbsp;&nbsp;`MIT`

[日本語](README.md)

───────────────

## Overview

A tool for uploading files to a server over SSH (rsync / scp) when FTP is not available. Even when a shared host's FTP or file manager is down for maintenance, you can upload as long as SSH works. Drive it from the interactive menu or straight from the command line.

- Platforms: macOS / Linux / Windows / WSL / BSD
- Requires: Python 3.9+, an OpenSSH client (ssh / scp). rsync is optional
- No dependencies (standard library only; colored output if `rich` is present)
- Nothing to install on the server

## Install

macOS / Linux / WSL / BSD:

```sh
curl -fsSL https://raw.githubusercontent.com/JP-WHack/ftpless/main/install.sh | sh
```

Windows (PowerShell):

```powershell
irm https://raw.githubusercontent.com/JP-WHack/ftpless/main/install.ps1 | iex
```

Installs to `~/.local/share/ftpless` (`%LOCALAPPDATA%\ftpless` on Windows) and adds the `ftpless` command. No admin rights required. You can also run it in place with `sh ftpless` (`ftpless.cmd` on Windows).

## Usage

```sh
ftpless
```

The first run starts a setup wizard for the host, port, user, key, remote directory, and local folder. A good first pass is 4 (connection test), 5 (dry run), then 1 (upload).

| Method | Behaviour |
|---|---|
| `auto` (default) | rsync when available on both sides, otherwise scp after confirmation |
| `rsync` | transfers only differences |
| `scp` | transfers everything and overwrites. Used on Windows |

## Command line

```sh
ftpless test                      # connection test
ftpless dry-run ./dist            # preview transfer (no upload)
ftpless upload ./dist -y          # upload without confirmation
ftpless config                    # show config location and contents
```

| Option | Env var | Meaning |
|---|---|---|
| `--host` | `FTPLESS_HOST` | host name |
| `-p`, `--port` | `FTPLESS_PORT` | port |
| `-u`, `--user` | `FTPLESS_USER` | user name |
| `-i`, `--key` | `FTPLESS_KEY` | private key (falls back to ssh-agent / default keys) |
| `-t`, `--to` | `FTPLESS_REMOTE_DIR` | remote directory |
| `-m`, `--method` | `FTPLESS_METHOD` | `auto` / `rsync` / `scp` |
| `--mkdir` | | create the remote directory if missing |
| `-y`, `--yes` | | skip confirmation (required when not run from a terminal) |

Values are resolved in order: options, environment variables, config file. Exit codes: `0` success, `1` failure, `2` missing config/args, `130` interrupted.

## Safety

Host key verification is never disabled. Files on the server are never deleted. The upload target is limited to the configured scope. Private key contents and passwords are never stored.

## License

MIT License — free for anyone to use, modify, and redistribute. See [LICENSE](LICENSE).

───────────────

<sub>MIT License · JP-WHack</sub>
