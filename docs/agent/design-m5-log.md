# 設計書: ログの記録と閲覧

| 項目 | 内容 |
| --- | --- |
| 対象要件 | L-01〜L-04 |
| ステータス | 実装済み（2026-12-07） |

## 保存先

| OS | ファイル |
| --- | --- |
| Windows | `%LOCALAPPDATA%\mu-mix\mu-mix.log` |
| macOS | `~/Library/Logs/mu-mix/mu-mix.log` |
| Linux | `~/.local/state/mu-mix/mu-mix.log` |

環境変数 `MU_MIX_LOG` でファイルを差し替えられる（テスト・画面確認用）。
1 MB を超えたら `mu-mix.log.1` に回し、2 世代だけ残す（L-03）。

## 記録するもの

| 場面 | 内容 | 記録する場所 |
| --- | --- | --- |
| 起動 | mu-mix・Python のバージョン、OS | `applog.setup()` |
| 曲を開く | 曲名 | `gui/main_window.py` |
| 分離 | モード、保存済みの再利用、使ったデバイス、所要時間 | `pipeline.py` |
| モデル読み込み・GPU の失敗 | デバイス名、CPU に切り替えた理由 | `separation/demucs_engine.py` |
| 書き出し・削除 | ファイル名、曲数 | `gui/main_window.py`, `gui/cache_dialog.py` |
| エラー・キャンセル | 画面に出したメッセージ。予期しないエラーはスタックトレース付き | `gui/workers.py`, `gui/main_window.py` |
| 捕まえていない例外 | スタックトレース（`sys.excepthook` / `threading.excepthook`） | `applog.py` |

- `mu_mix` は INFO 以上、他のライブラリは WARNING 以上を記録する。
- ホームフォルダは `~` に置き換える（L-04）。
- 音声コールバックの中では記録しない。

## コンソールの無い配布版

`sys.stdout` / `sys.stderr` が None になるので、`applog.redirect_output()` でログに流す。
ダウンロードの進捗表示は `\r` で上書きされる行を捨て、確定した行だけを残す。

## 画面

右下の［データ整理］の右に［ログ］ボタンを置く。

- 読み取り専用で全文を表示し、開いている間は 1 秒ごとに追記を反映する。末尾を見ているときは末尾に追従する。
- ［コピー］［フォルダを開く］［閉じる］。
- 「曲名が含まれる」ことを画面に書く。

| ファイル | 役割 |
| --- | --- |
| `applog.py` | 保存先・設定・出力の差し替え・読み出し（GUI に依存しない） |
| `gui/log_dialog.py` | 閲覧ダイアログ |
