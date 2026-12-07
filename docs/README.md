# docs

| フォルダ | 中身 | 主な読み手 |
| --- | --- | --- |
| [agent/](agent/) | 要件定義書・設計書など、開発の正となる文書。Claude Code はまずここを読む | 開発者・Claude Code |
| [setup/](setup/) | 実行ファイル版のインストール・使い方の手順 | 利用者 |
| [source/](source/) | ソースコードから使う手順 | GPU やコマンドを使う人・開発者 |
| [review/](review/) | コードレビュー・動作確認の記録 | 開発者 |
| [archive/](archive/) | 役目を終えた古い文書（完了したマイルストーンの作業メモ、置き換えられた設計など） | 参照のみ |

画像は `icons/`（アイコン・ヘッダー）と `images/`（README・使い方の画面画像）に置きます。

## agent/

| 文書 | 内容 |
| --- | --- |
| [requirements.md](agent/requirements.md) | 要件定義書（要件 ID の正） |
| [design-m1-separation.md](agent/design-m1-separation.md) | M1 設計書: 音源分離 CLI とステム保存 |
| [design-m2-mixer.md](agent/design-m2-mixer.md) | M2 設計書: リアルタイムミキサー（音量・M/S・速度変更・A-B ループ） |
| [design-m3-gui.md](agent/design-m3-gui.md) | M3 設計書: GUI（ミキサー卓風の画面） |
| [design-m4-stage-export-project.md](agent/design-m4-stage-export-project.md) | M4 設計書: 段階モード・書き出し・設定の保存 |
| [design-m5-cache.md](agent/design-m5-cache.md) | 設計書: 保存データの整理 |
| [design-m5-gpu.md](agent/design-m5-gpu.md) | 設計書: CPU / GPU の切り替え |
| [design-m5-log.md](agent/design-m5-log.md) | 設計書: ログ |
| [design-m6-practice-playlist.md](agent/design-m6-practice-playlist.md) | M6 設計書: 練習機能とプレイリスト |
| [design-m7-presets.md](agent/design-m7-presets.md) | M7 設計書: モードプリセット |
| [build.md](agent/build.md) | 実行ファイルの作り方と配布 |

## setup/（使う人向け）

読む順: インストール → 使い方 → 困ったとき

| 文書 | 内容 |
| --- | --- |
| [install-macos.md](setup/install-macos.md) / [install-windows.md](setup/install-windows.md) / [install-linux.md](setup/install-linux.md) | OS ごとのインストールと起動（ここには使い方を書かない） |
| [usage.md](setup/usage.md) | 使い方（全 OS 共通） |
| [troubleshooting.md](setup/troubleshooting.md) | 困ったとき（全 OS 共通） |

## review/

| 文書 | 内容 |
| --- | --- |
| [2026-12-07-m5-mac-checklist.md](review/2026-12-07-m5-mac-checklist.md) | M5: Mac での動作確認チェックリスト（結果の記録欄つき） |

## ルール

- 文書名は英小文字とハイフン（例: `design-m2-mixer.md`）。
- 設計書は `design-<マイルストーン>-<対象>.md`、レビュー記録は `review/YYYY-MM-DD-<対象>.md`。
- 古くなった文書は消さずに `archive/` へ移し、先頭に「アーカイブ日・理由・後継文書」を書く。
