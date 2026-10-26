#!/bin/sh
set -eu

INSTALL_DIR="${FTPLESS_HOME:-${XDG_DATA_HOME:-$HOME/.local/share}/ftpless}"
BIN_DIR="${FTPLESS_BIN_DIR:-$HOME/.local/bin}"
CONFIG_DIR="${FTPLESS_CONFIG_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/ftpless}"
PURGE=0
[ "${1:-}" = "--purge" ] && PURGE=1

removed() { printf '  ✔ removed %s\n' "$1"; }

link="$BIN_DIR/ftpless"
if [ -L "$link" ]; then rm -f "$link" && removed "$link"; fi
for f in "${XDG_DATA_HOME:-$HOME/.local/share}/applications/ftpless.desktop" "$HOME/Desktop/ftpless.command"; do
    if [ -f "$f" ]; then rm -f "$f" && removed "$f"; fi
done
if [ -d "$INSTALL_DIR" ] && [ -f "$INSTALL_DIR/src/ftpless/__init__.py" ]; then
    rm -rf "$INSTALL_DIR" && removed "$INSTALL_DIR"
fi
if [ "$PURGE" = 1 ] && [ -d "$CONFIG_DIR" ]; then
    rm -rf "$CONFIG_DIR" && removed "$CONFIG_DIR"
elif [ -d "$CONFIG_DIR" ]; then
    printf '  i 設定・履歴は残しました / kept settings & history: %s (--purge で削除)\n' "$CONFIG_DIR"
fi
printf '  i シェル設定の "# added by ftpless installer" の行は不要なら手動で削除してください。\n'
printf '    Remove the "# added by ftpless installer" line from your shell rc if you no longer need it.\n'
printf '\nftpless をアンインストールしました / ftpless has been uninstalled.\n'
