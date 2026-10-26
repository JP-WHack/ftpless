from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Explanation:
    title: str
    detail: str


_RULES: list[tuple[re.Pattern, str, str]] = [
    (
        re.compile(r"UNPROTECTED PRIVATE KEY FILE|bad permissions", re.I),
        "秘密鍵ファイルの権限が広すぎます (UNPROTECTED PRIVATE KEY FILE)",
        "他のユーザーが読める秘密鍵は ssh が使用を拒否します。メニュー「4. SSH接続テスト」から修正できます。\n"
        "  macOS / Linux : chmod 600 <秘密鍵のパス>\n"
        "  Windows       : icacls <秘密鍵のパス> /inheritance:r /grant:r \"<ユーザー名>:R\"",
    ),
    (
        re.compile(r"Permission denied \(publickey", re.I),
        "公開鍵認証に失敗しました (Permission denied (publickey))",
        "・秘密鍵ファイルのパスが正しいか（メニュー 7 で確認）\n"
        "・SSHユーザー名が正しいか\n"
        "・サーバー（コントロールパネルや ~/.ssh/authorized_keys）に、この鍵の公開鍵が登録されているか\n"
        "・鍵にパスフレーズがある場合は正しく入力したか\n"
        "を確認してください。",
    ),
    (
        re.compile(r"REMOTE HOST IDENTIFICATION HAS CHANGED", re.I),
        "サーバーのホスト鍵が以前と変わっています",
        "なりすまし（中間者攻撃）の可能性があるため接続を中止しました。\n"
        "サーバー移行などで正当に変わったことを確認できた場合のみ、\n"
        "  ssh-keygen -R \"[ホスト名]:ポート\"\n"
        "で古い記録を削除してから、もう一度接続テストを行ってください。",
    ),
    (
        re.compile(r"Host key verification failed", re.I),
        "ホスト鍵の検証に失敗しました (Host key verification failed)",
        "初回接続時のホスト鍵確認で yes と答えなかったか、登録済みの鍵と一致しませんでした。\n"
        "メニュー「4. SSH接続テスト」を実行し、表示されたフィンガープリントを確認してから yes と入力してください。",
    ),
    (
        re.compile(r"Could not resolve hostname|nodename nor servname", re.I),
        "ホスト名を解決できません",
        "接続先ホスト名の綴り、またはインターネット接続を確認してください。",
    ),
    (
        re.compile(r"Connection timed out|Operation timed out|timed out", re.I),
        "接続がタイムアウトしました (Connection timed out)",
        "・ホスト名とポート番号が正しいか（レンタルサーバーは 22 以外のことが多い：\n"
        "  例 ConoHa WING 8022 / エックスサーバー 10022 / ロリポップ！ 2222）\n"
        "・サーバーのコントロールパネルで SSH が有効（ON）になっているか\n"
        "・接続元 IP の制限や、社内ネットワーク・ファイアウォールでポートが遮断されていないか\n"
        "を確認してください。",
    ),
    (
        re.compile(r"Connection refused", re.I),
        "接続を拒否されました (Connection refused)",
        "指定したポートで SSH が待ち受けていません。ポート番号と、\n"
        "コントロールパネルで SSH が有効になっているかを確認してください。",
    ),
    (
        re.compile(r"rsync: (command )?not found|rsync: No such file or directory|command not found: rsync|bash: rsync", re.I),
        "rsync が利用できません",
        "サーバーまたはこの端末で rsync が見つかりません。\n"
        "メニュー「6. 転送方式の変更」で scp を選ぶと転送できます。",
    ),
    (
        re.compile(r"subsystem request failed|sftp-server.*not found|Received message too long", re.I),
        "サーバーで SFTP が使えません（scp が SFTP 経由で送信できません）",
        "新しい scp（OpenSSH 9 以降）は内部で SFTP を使います。サーバー側で SFTP が無効な場合は、\n"
        "旧 SCP プロトコルを使うよう環境変数を設定して再実行してください：\n"
        "  macOS / Linux : FTPLESS_SCP_LEGACY=1 ftpless\n"
        "  Windows       : set FTPLESS_SCP_LEGACY=1  （PowerShell: $env:FTPLESS_SCP_LEGACY=1）\n"
        "rsync が使える場合は、転送方式を rsync にするのもおすすめです。",
    ),
    (
        re.compile(r"No space left on device|Disk quota exceeded", re.I),
        "サーバーの容量が不足しています",
        "不要なファイルを整理するか、プランの容量を確認してください。",
    ),
    (
        re.compile(r"Read-only file system|Permission denied(?! \(publickey)|mkstemp .* failed", re.I),
        "転送先に書き込めません (Permission denied)",
        "アップロード先ディレクトリに書き込み権限がありません。\n"
        "アップロード先が自分のホームディレクトリ配下（書き込みできる場所）か確認してください。",
    ),
    (
        re.compile(r"No such file or directory", re.I),
        "ファイルまたはディレクトリが見つかりません (No such file or directory)",
        "転送元のパス、またはアップロード先ディレクトリが存在するか確認してください。\n"
        "秘密鍵ファイルのパスが間違っている場合にも表示されます。",
    ),
    (
        re.compile(
            r"Broken pipe|Connection reset|Connection closed|connection unexpectedly closed|"
            r"Timeout, server .* not responding|Network is unreachable|error in rsync protocol data stream",
            re.I,
        ),
        "ネットワーク接続が切断されました",
        "通信が途中で切れました。一部のファイルだけが転送された可能性があります。\n"
        "ネットワークを確認し、もう一度アップロードしてください（rsync なら差分だけ再送されます）。",
    ),
]

_RSYNC_CODES = {
    1: "rsync のオプション指定エラーです（古い rsync / openrsync で未対応の可能性）。",
    3: "転送先ディレクトリの選択に失敗しました。",
    5: "rsync の通信開始に失敗しました。",
    10: "ソケット入出力エラーです（ネットワークを確認してください）。",
    11: "ファイル入出力エラーです。",
    12: "rsync の通信データにエラーがありました（接続断の可能性）。",
    20: "転送が中断されました（シグナル受信）。",
    23: "一部のファイルを転送できませんでした（部分転送）。",
    24: "転送中に一部の転送元ファイルが消えました。",
    30: "送受信がタイムアウトしました。",
    35: "接続待ちがタイムアウトしました。",
}


def explain(stderr: str, returncode: int | None = None, method: str | None = None,
            interrupted: bool = False) -> list[Explanation]:
    result: list[Explanation] = []
    if interrupted:
        result.append(
            Explanation(
                "ユーザーによりキャンセルされました（転送中断）",
                "Ctrl+C により処理を中断しました。中断までに一部のファイルが転送（または途中まで書き込み）\n"
                "されている可能性があります。もう一度アップロードを実行すると最新の状態にそろえられます。",
            )
        )
        return result
    seen = set()
    for pattern, title, detail in _RULES:
        if pattern.search(stderr or "") and title not in seen:
            seen.add(title)
            result.append(Explanation(title, detail))
    if method == "rsync" and returncode in _RSYNC_CODES:
        result.append(Explanation(f"rsync 終了コード {returncode}", _RSYNC_CODES[returncode]))
    if returncode == 127 and not result:
        result.append(Explanation(
            "コマンドが見つかりません",
            "ssh / rsync / scp がインストールされているか確認してください。\n"
            "  Windows : 設定 → システム → オプション機能 → 「OpenSSH クライアント」を追加\n"
            "  Linux   : sudo apt install openssh-client rsync（ディストリビューションに合わせて）\n"
            "  macOS   : 標準で入っています（新しい rsync は brew install rsync）",
        ))
    if not result and returncode not in (0, None):
        result.append(
            Explanation(
                f"処理に失敗しました（終了コード {returncode}）",
                "上に表示されたエラーメッセージを確認してください。メニュー「8. 転送履歴・ログを見る」で詳細を確認できます。",
            )
        )
    return result
