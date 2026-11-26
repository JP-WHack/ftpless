<div align="center">

# ftpless

**FTP が使えないときに、SSH 経由でサーバーへアップロードする CLI ツール**

![Python](https://img.shields.io/badge/Python-3.9+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-macOS_%7C_Linux_%7C_Windows-4E5D6C?style=for-the-badge)
![Dependencies](https://img.shields.io/badge/Dependencies-None-2D3748?style=for-the-badge)
![License](https://img.shields.io/badge/License-MIT-3DA639?style=for-the-badge)

</div>

---

## 📖 概要

FTP が使えないときに、SSH 経由（rsync / scp）でサーバーへファイルをアップロードするツールです。

レンタルサーバーの FTP やファイルマネージャーがメンテナンス中でも、SSH で接続できればアップロードできます。対話メニューで番号を選んで操作するほか、コマンドラインからも実行できます。

[English](README.en.md)

- 対応 OS: macOS / Linux / Windows / WSL / BSD
- 必要なもの: Python 3.9 以上、OpenSSH クライアント（ssh / scp）。rsync は任意
- 依存パッケージなし（標準ライブラリのみ。rich があればカラー表示）
- サーバー側に追加のインストールは不要

## 📥 インストール

macOS / Linux / WSL / BSD:

```sh
curl -fsSL https://raw.githubusercontent.com/JP-WHack/ftpless/main/install.sh | sh
```

Windows (PowerShell):

```powershell
irm https://raw.githubusercontent.com/JP-WHack/ftpless/main/install.ps1 | iex
```

`~/.local/share/ftpless`（Windows は `%LOCALAPPDATA%\ftpless`）にインストールされ、`ftpless` コマンドが使えるようになります。管理者権限は不要です。

インストールせずに使う場合:

```sh
git clone https://github.com/JP-WHack/ftpless.git
cd ftpless
sh ftpless            # macOS / Linux / WSL / BSD
ftpless.cmd           # Windows
```

ZIP でダウンロードした場合も同じです。実行権限は不要です。

## 💻 使い方

```sh
ftpless
```

初回起動時に設定ウィザードが始まります。サーバーの種類、ホスト名、ポート、ユーザー名、秘密鍵、アップロード先、ローカルフォルダを順に入力します。`[ ]` 内は既定値です。アップロード先はサーバーのホームディレクトリを自動で検出し、ホームからの相対パスで指定できます。空欄にするとサーバー上のフォルダ一覧から選べます。

メインメニュー:

```text
====================================================
               ftpless SSH Deploy
====================================================

 FTPを使わずSSH経由でファイルをアップロードします。

 接続先 : sv1234.xserver.jp
 SSHユーザー : alice
 ポート : 10022
 転送方式 : AUTO (rsync優先)
 転送元 : /Users/alice/Sites/my-site
 転送先 : /home/alice/example.com/public_html/

----------------------------------------------------
 メニュー
----------------------------------------------------

 1. ファイル・フォルダをアップロード
 2. アップロード先を変更
 3. ローカルフォルダを選択
 4. SSH接続テスト
 5. アップロード内容を確認（ドライラン）
 6. 転送方式の変更（AUTO / rsync / scp）
 7. 接続設定の確認・変更
 8. 転送履歴・ログを見る
 9. 設定を保存
 0. 終了

番号を入力してください >
```

初回は 4（接続テスト）、5（ドライラン）、1（アップロード）の順に実行するのがおすすめです。

### 転送の仕様

- フォルダを指定した場合は、フォルダの中身をアップロード先へ転送します。
- `.htaccess` などの隠しファイルも転送します。
- 同名のファイルは上書きします。サーバーにしかないファイルは削除しません（`--delete` は使いません）。
- 転送前に必ず確認します。失敗しても別の転送方式へ自動では切り替えません。

| 転送方式 | 内容 |
|---|---|
| `auto`（既定） | ローカルとサーバーの両方に rsync があれば rsync、なければ確認のうえ scp |
| `rsync` | 差分のみ転送 |
| `scp` | すべて転送して上書き。Windows ではこちらを使用 |

## ⌨️ コマンドライン

```sh
ftpless test                      # 接続テスト
ftpless dry-run ./dist            # 転送内容の確認（転送しない）
ftpless upload ./dist -y          # 確認なしでアップロード
ftpless upload ./site --host example.com -p 2222 -u alice \
    -i ~/.ssh/id_ed25519 --to public_html/ --mkdir -y
ftpless config                    # 設定ファイルの場所と内容
```

接続先などの値は、オプション、環境変数、設定ファイルの順に優先されます。オプションと環境変数の値は設定ファイルに保存されません。

| オプション | 環境変数 | 内容 |
|---|---|---|
| `--host` | `FTPLESS_HOST` | ホスト名 |
| `-p`, `--port` | `FTPLESS_PORT` | ポート |
| `-u`, `--user` | `FTPLESS_USER` | ユーザー名 |
| `-i`, `--key` | `FTPLESS_KEY` | 秘密鍵。省略時は ssh-agent や `~/.ssh` の既定の鍵 |
| `-t`, `--to` | `FTPLESS_REMOTE_DIR` | アップロード先。絶対パスまたはホームからの相対パス |
| `--base` | `FTPLESS_BASE` | アップロード先として許可する範囲。既定はサーバーのホーム |
| `-m`, `--method` | `FTPLESS_METHOD` | `auto` / `rsync` / `scp` |
| `--mkdir` | | アップロード先がなければ作成 |
| `-y`, `--yes` | | 確認しない。端末以外から実行する場合は必須 |
| `--plain` | `NO_COLOR` | カラー表示なし |
| `--config-dir` | `FTPLESS_CONFIG_DIR` | 設定・履歴の保存先 |
| | `FTPLESS_SCP_LEGACY=1` | 旧 SCP プロトコル（`scp -O`）を使用。SFTP が無効なサーバー向け |

終了コード: `0` 成功、`1` 失敗、`2` 設定や引数の不足、`130` 中断

GitHub Actions で使う例:

```yaml
- run: curl -fsSL https://raw.githubusercontent.com/JP-WHack/ftpless/main/install.sh | sh -s -- --no-rich --no-modify-path
- run: |
    install -m 700 -d ~/.ssh
    printf '%s\n' "${{ secrets.SSH_PRIVATE_KEY }}" > ~/.ssh/deploy_key
    chmod 600 ~/.ssh/deploy_key
    printf '%s\n' "${{ secrets.SSH_KNOWN_HOSTS }}" >> ~/.ssh/known_hosts
- run: ~/.local/bin/ftpless upload ./public --mkdir -y
  env:
    FTPLESS_HOST: ${{ secrets.SSH_HOST }}
    FTPLESS_PORT: ${{ secrets.SSH_PORT }}
    FTPLESS_USER: ${{ secrets.SSH_USER }}
    FTPLESS_KEY: ~/.ssh/deploy_key
    FTPLESS_REMOTE_DIR: public_html/
```

`SSH_KNOWN_HOSTS` には `ssh-keyscan -p <ポート> <ホスト>` の出力を、フィンガープリントを確認したうえで登録してください。

## 🗄️ レンタルサーバーの設定例

| サーバー | ポート | ホスト名の例 | 公開フォルダの例（ホームからの相対パス） |
|---|---|---|---|
| ConoHa WING | 8022 | `wwwNNNN.conoha.ne.jp` | `public_html/<ドメイン>/` |
| エックスサーバー | 10022 | `svNNNN.xserver.jp` | `<ドメイン>/public_html/` |
| さくらのレンタルサーバ | 22 | `<アカウント>.sakura.ne.jp` | `www/` |
| ロリポップ！ | 2222 | `ssh.lolipop.jp` | `web/` |
| SiteGround | 18765 | `ssh.<ドメイン>` | `www/<ドメイン>/public_html/` |
| Hostinger | 65002 | サーバーの IP アドレス | `domains/<ドメイン>/public_html/` |
| VPS など | 22 | | `/var/www/html/` など（`--base` で範囲を指定） |

プランや時期によって変わることがあるため、各社のマニュアルで確認してください。事前にコントロールパネルで SSH を有効にし、公開鍵を登録しておく必要があります。

## ⚙️ 設定ファイル

| OS | 場所 |
|---|---|
| macOS / Linux | `~/.config/ftpless/`（`$XDG_CONFIG_HOME` に対応） |
| Windows | `%APPDATA%\ftpless\` |

`config.toml` に接続設定、`history.jsonl` に転送履歴、`logs/` に実行ログを保存します。秘密鍵はパスのみ保存し、ログでは伏せ字にします。複数のサイトを使い分ける場合は `--config-dir` で保存先を分けてください。

## 🔍 エラーと対処

エラー時は原因と対処を表示します。主なもの:

| エラー | 対処 |
|---|---|
| `Permission denied (publickey)` | ユーザー名と秘密鍵、サーバーへの公開鍵の登録を確認 |
| `UNPROTECTED PRIVATE KEY FILE` | 秘密鍵の権限を 600 に。接続テストから修正できます |
| `Connection timed out` / `Connection refused` | ホスト名・ポート、SSH が有効か、IP 制限やファイアウォールを確認 |
| `Host key verification failed` | 接続テストでフィンガープリントを確認して `yes` |
| `REMOTE HOST IDENTIFICATION HAS CHANGED` | なりすましの可能性があります。正当な変更と確認できた場合のみ `ssh-keygen -R "[ホスト]:ポート"` |
| `subsystem request failed` | サーバーで SFTP が無効です。`FTPLESS_SCP_LEGACY=1` を指定 |

パスフレーズ付きの鍵も使えます。`~/.ssh/config` の設定（ProxyJump など）も反映されます。

## 🔒 安全面

- ホスト鍵の検証を無効にしません。
- サーバー上のファイルを削除しません。
- アップロード先はホームなど指定した範囲の中に限ります。空白やシェルの特殊文字を含むパスは受け付けません。
- 秘密鍵の内容やパスワードを保存しません。

## 🧹 アンインストール

```sh
sh ~/.local/share/ftpless/uninstall.sh            # --purge で設定・履歴も削除
```

```powershell
& "$env:LOCALAPPDATA\ftpless\uninstall.ps1"       # -Purge で設定・履歴も削除
```

## 🧪 開発

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -e '.[dev,color]'
pytest
```

## 📄 ライセンス

MIT

---

<div align="center">
  <sub><i>FTP が無くても、SSH さえあれば。</i></sub><br>
  <sub>© 2026 <a href="https://github.com/JP-WHack">JP-WHack</a></sub>
</div>
