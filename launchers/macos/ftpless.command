#!/bin/bash
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
export LANG="${LANG:-ja_JP.UTF-8}"
HERE="$(cd "$(dirname "$0")" && pwd)"

clear
if command -v ftpless >/dev/null 2>&1; then
    ftpless
elif [ -f "$HERE/../../ftpless" ]; then
    sh "$HERE/../../ftpless"
else
    echo "ftpless が見つかりません / ftpless was not found."
    echo
    echo "  先にインストールしてください / Install it first:"
    echo "    sh install.sh"
fi

echo
read -n 1 -s -r -p " 何かキーを押すと閉じます / Press any key to close..."
echo
exit 0
