#!/bin/sh
set -eu

REPO="${FTPLESS_REPO:-JP-WHack/ftpless}"
REF="${FTPLESS_REF:-main}"
INSTALL_DIR="${FTPLESS_HOME:-${XDG_DATA_HOME:-$HOME/.local/share}/ftpless}"
BIN_DIR="${FTPLESS_BIN_DIR:-$HOME/.local/bin}"
WITH_RICH=1
MODIFY_PATH=1
SHORTCUT=0

usage() {
    cat <<'USAGE'
Usage: install.sh [options]
  curl -fsSL https://raw.githubusercontent.com/JP-WHack/ftpless/main/install.sh | sh -s -- [options]

  --shortcut         Desktop (macOS) / app menu (Linux) launcher
  --no-rich          skip the optional color library (rich)
  --no-modify-path   do not add the bin directory to your shell rc
  --ref REF          branch or tag to download (default: main)
  --prefix DIR       install directory (default: ~/.local/share/ftpless)
  --bin-dir DIR      command directory (default: ~/.local/bin)

  FTPLESS_REPO=owner/repo changes the download source.
USAGE
}

while [ $# -gt 0 ]; do
    case $1 in
        --shortcut) SHORTCUT=1 ;;
        --no-rich) WITH_RICH=0 ;;
        --no-modify-path) MODIFY_PATH=0 ;;
        --ref) REF=${2:?--ref needs a value}; shift ;;
        --prefix) INSTALL_DIR=${2:?--prefix needs a value}; shift ;;
        --bin-dir) BIN_DIR=${2:?--bin-dir needs a value}; shift ;;
        -h | --help) usage; exit 0 ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
    shift
done

if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then
    B=$(printf '\033[1m'); G=$(printf '\033[32m'); Y=$(printf '\033[33m'); R=$(printf '\033[31m'); C=$(printf '\033[36m'); N=$(printf '\033[0m')
else
    B=''; G=''; Y=''; R=''; C=''; N=''
fi
step() { printf '\n%s==>%s %s%s%s\n' "$C" "$N" "$B" "$*" "$N"; }
ok() { printf '  %s✔%s %s\n' "$G" "$N" "$*"; }
warn() { printf '  %s!%s %s\n' "$Y" "$N" "$*"; }
die() { printf '  %s✖ %s%s\n' "$R" "$*" "$N" >&2; exit 1; }

printf '%s\n' "${C}${B}"
cat <<'BANNER'
   __ _         _
  / _| |_ _ __ | | ___  ___ ___
 | |_| __| '_ \| |/ _ \/ __/ __|
 |  _| |_| |_) | |  __/\__ \__ \
 |_|  \__| .__/|_|\___||___/___/
         |_|   deploy over SSH when FTP is down
BANNER
printf '%s' "$N"

step "必要なコマンドを確認 / Checking requirements"
PY=""
for c in python3 python; do
    if command -v "$c" >/dev/null 2>&1 &&
        "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then
        PY=$(command -v "$c")
        break
    fi
done
[ -n "$PY" ] || die "Python 3.9 以上が必要です / Python 3.9+ is required (e.g. 'sudo apt install python3', 'brew install python3')"
ok "Python: $("$PY" -c 'import platform; print(platform.python_version())') ($PY)"

if command -v ssh >/dev/null 2>&1; then
    ok "ssh: $(command -v ssh)"
else
    warn "ssh が見つかりません / ssh not found — install OpenSSH client (e.g. 'sudo apt install openssh-client')"
fi
if command -v rsync >/dev/null 2>&1; then
    ok "rsync: $(command -v rsync)"
else
    warn "rsync が見つかりません（scp で転送できます）/ rsync not found — scp will be used (optional: install rsync)"
fi

step "ファイルを用意 / Fetching ftpless"
SRC_DIR=""
case $0 in
    */install.sh | install.sh)
        d=$(CDPATH='' cd -- "$(dirname -- "$0")" 2>/dev/null && pwd || true)
        if [ -n "$d" ] && [ -f "$d/src/ftpless/__init__.py" ]; then SRC_DIR=$d; fi
        ;;
esac

TMP=""
cleanup() { if [ -n "$TMP" ]; then rm -rf "$TMP"; fi; }
trap cleanup EXIT INT TERM

if [ -n "$SRC_DIR" ]; then
    ok "ローカルのフォルダを使用 / using local checkout: $SRC_DIR"
else
    TMP=$(mktemp -d 2>/dev/null || mktemp -d -t ftpless)
    URL="https://github.com/$REPO/archive/$REF.tar.gz"
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL "$URL" -o "$TMP/src.tar.gz" || die "ダウンロード失敗 / download failed: $URL"
    elif command -v wget >/dev/null 2>&1; then
        wget -qO "$TMP/src.tar.gz" "$URL" || die "ダウンロード失敗 / download failed: $URL"
    else
        die "curl または wget が必要です / curl or wget is required"
    fi
    tar -xzf "$TMP/src.tar.gz" -C "$TMP" || die "展開に失敗 / failed to extract archive"
    for d in "$TMP"/*/; do
        if [ -f "${d}src/ftpless/__init__.py" ]; then SRC_DIR=${d%/}; fi
    done
    [ -n "$SRC_DIR" ] || die "アーカイブに ftpless が見つかりません / ftpless not found in archive"
    ok "ダウンロード完了 / downloaded $REPO@$REF"
fi

step "インストール / Installing to $INSTALL_DIR"
mkdir -p "$INSTALL_DIR"
SRC_REAL=$(cd "$SRC_DIR" && pwd -P)
DST_REAL=$(cd "$INSTALL_DIR" && pwd -P)
if [ "$SRC_REAL" != "$DST_REAL" ]; then
    rm -rf "$INSTALL_DIR/src" "$INSTALL_DIR/launchers"
    for item in src launchers ftpless uninstall.sh LICENSE; do
        if [ -e "$SRC_DIR/$item" ]; then cp -R "$SRC_DIR/$item" "$INSTALL_DIR/"; fi
    done
fi
chmod +x "$INSTALL_DIR/ftpless" "$INSTALL_DIR/uninstall.sh" 2>/dev/null || true
chmod +x "$INSTALL_DIR/launchers/macos/ftpless.command" 2>/dev/null || true
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$INSTALL_DIR/src/ftpless/__init__.py")
ok "ftpless $VERSION"

if [ "$WITH_RICH" = 1 ]; then
    step "カラー表示ライブラリ（任意）/ Optional color support (rich)"
    if [ -x "$INSTALL_DIR/.venv/bin/python" ] || "$PY" -m venv "$INSTALL_DIR/.venv" >/dev/null 2>&1; then
        if "$INSTALL_DIR/.venv/bin/python" -m pip install -q --disable-pip-version-check --upgrade "rich>=13" >/dev/null 2>&1; then
            ok "rich をインストールしました / rich installed"
        else
            warn "rich を入れられませんでした（白黒表示で動作します）/ could not install rich — plain output will be used"
        fi
    else
        rm -rf "$INSTALL_DIR/.venv"
        warn "venv を作れません（白黒表示で動作します）/ python venv unavailable — plain output will be used"
        warn "Debian/Ubuntu: sudo apt install python3-venv で有効になります"
    fi
fi

step "コマンドを登録 / Linking command"
mkdir -p "$BIN_DIR"
ln -sf "$INSTALL_DIR/ftpless" "$BIN_DIR/ftpless"
ok "$BIN_DIR/ftpless -> $INSTALL_DIR/ftpless"

case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *)
        if [ "$MODIFY_PATH" = 1 ]; then
            MARK="# added by ftpless installer"
            shell_name=$(basename "${SHELL:-sh}")
            case $shell_name in
                zsh) RC="$HOME/.zshrc"; LINE="export PATH=\"$BIN_DIR:\$PATH\"" ;;
                bash)
                    if [ "$(uname -s)" = Darwin ]; then RC="$HOME/.bash_profile"; else RC="$HOME/.bashrc"; fi
                    LINE="export PATH=\"$BIN_DIR:\$PATH\""
                    ;;
                fish) RC="$HOME/.config/fish/config.fish"; LINE="fish_add_path \"$BIN_DIR\"" ;;
                *) RC="$HOME/.profile"; LINE="export PATH=\"$BIN_DIR:\$PATH\"" ;;
            esac
            mkdir -p "$(dirname "$RC")"
            if ! grep -qs "$MARK" "$RC"; then
                printf '\n%s\n%s\n' "$MARK" "$LINE" >>"$RC"
                ok "PATH を $RC に追加しました / added $BIN_DIR to PATH in $RC"
            fi
            warn "新しいターミナルを開くと ftpless コマンドが使えます / open a new terminal to use 'ftpless'"
        else
            warn "$BIN_DIR を PATH に追加してください / add $BIN_DIR to your PATH"
        fi
        ;;
esac

if [ "$SHORTCUT" = 1 ]; then
    step "ショートカット / Shortcut"
    case $(uname -s) in
        Darwin)
            DESK="$HOME/Desktop"
            mkdir -p "$DESK"
            cp "$INSTALL_DIR/launchers/macos/ftpless.command" "$DESK/ftpless.command"
            chmod +x "$DESK/ftpless.command"
            ok "$DESK/ftpless.command（ダブルクリックで起動 / double-click to launch）"
            ;;
        *)
            APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
            mkdir -p "$APPS"
            cat >"$APPS/ftpless.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=ftpless
Comment=Upload files over SSH when FTP is down
Exec="$INSTALL_DIR/ftpless"
Terminal=true
Icon=utilities-terminal
Categories=Network;FileTransfer;Development;
DESKTOP
            ok "$APPS/ftpless.desktop（アプリ一覧から起動 / launch from your app menu）"
            ;;
    esac
fi

printf '\n%s%sインストール完了 / Installed!%s\n\n' "$G" "$B" "$N"
printf '  %sftpless%s           対話メニューを起動 / start the interactive menu\n' "$B" "$N"
printf '  %sftpless --help%s    コマンドラインの使い方 / command-line usage\n' "$B" "$N"
printf '  %ssh %s/uninstall.sh%s  アンインストール / uninstall\n\n' "$B" "$INSTALL_DIR" "$N"
