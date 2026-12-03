# ftpless

> FTP が落ちていても、SSH さえ通ればアップロードできる依存ゼロの CLI。

`Python 3.9+`&nbsp;&nbsp;`Zero dependencies`&nbsp;&nbsp;`MIT`

[English](README.en.md)

───────────────

## Overview

FTP が使えないときに、SSH 経由（rsync / scp）でサーバーへファイルをアップロードするツール。レンタルサーバーの FTP やファイルマネージャーがメンテナンス中でも、SSH で接続できればアップロードできる。対話メニューからも、コマンドラインからも実行できる。

- 対応 OS: macOS / Linux / Windows / WSL / BSD
- 必要なもの: Python 3.9 以上、OpenSSH クライアント（ssh / scp）。rsync は任意
- 依存パッケージなし（標準ライブラリのみ。rich があればカラー表示）
- サーバー側に追加のインストールは不要

## Install

macOS / Linux / WSL / BSD:

```sh
curl -fsSL https://raw.githubusercontent.com/JP-WHack/ftpless/main/install.sh | sh
```

Windows (PowerShell):

```powershell
irm https://raw.githubusercontent.com/JP-WHack/ftpless/main/install.ps1 | iex
```

`~/.local/share/ftpless`（Windows は `%LOCALAPPDATA%\ftpless`）にインストールされ、`ftpless` コマンドが使えるようになる。管理者権限は不要。インストールせずに `sh ftpless`（Windows は `ftpless.cmd`）で直接実行してもよい。

## Usage

```sh
ftpless
```

初回起動時に設定ウィザードが始まる。サーバーの種類・ホスト名・ポート・ユーザー名・秘密鍵・アップロード先・ローカルフォルダを順に入力する。はじめは 4（接続テスト）、5（ドライラン）、1（アップロード）の順がおすすめ。

| 転送方式 | 内容 |
|---|---|
| `auto`（既定） | 両側に rsync があれば rsync、なければ確認のうえ scp |
| `rsync` | 差分のみ転送 |
| `scp` | すべて転送して上書き。Windows ではこちら |

## Command line

```sh
ftpless test                      # 接続テスト
ftpless dry-run ./dist            # 転送内容の確認（転送しない）
ftpless upload ./dist -y          # 確認なしでアップロード
ftpless config                    # 設定ファイルの場所と内容
```

| オプション | 環境変数 | 内容 |
|---|---|---|
| `--host` | `FTPLESS_HOST` | ホスト名 |
| `-p`, `--port` | `FTPLESS_PORT` | ポート |
| `-u`, `--user` | `FTPLESS_USER` | ユーザー名 |
| `-i`, `--key` | `FTPLESS_KEY` | 秘密鍵。省略時は ssh-agent や既定の鍵 |
| `-t`, `--to` | `FTPLESS_REMOTE_DIR` | アップロード先 |
| `-m`, `--method` | `FTPLESS_METHOD` | `auto` / `rsync` / `scp` |
| `--mkdir` | | アップロード先がなければ作成 |
| `-y`, `--yes` | | 確認しない（端末以外から実行する場合は必須） |

接続先などの値は、オプション、環境変数、設定ファイルの順に優先される。終了コードは `0` 成功、`1` 失敗、`2` 設定・引数の不足、`130` 中断。

## Config files

| OS | 場所 |
|---|---|
| macOS / Linux | `~/.config/ftpless/` |
| Windows | `%APPDATA%\ftpless\` |

`config.toml` に接続設定、`history.jsonl` に転送履歴、`logs/` に実行ログを保存する。秘密鍵はパスのみ保存し、ログでは伏せ字にする。

## Safety

ホスト鍵の検証は無効化しない。サーバー上のファイルは削除しない。アップロード先はホームなど指定した範囲の中に限る。秘密鍵の内容やパスワードは保存しない。

## Development

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -e '.[dev,color]'
pytest
```

## License

MIT License — 誰でも自由に利用・改変・再配布できる。詳細は [LICENSE](LICENSE) を参照。

───────────────

<sub>MIT License · JP-WHack</sub>
