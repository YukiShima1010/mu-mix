# Changelog

このプロジェクトの主な変更点を記録します。
形式は [Keep a Changelog](https://keepachangelog.com/ja/1.1.0/) に、
バージョン番号は [Semantic Versioning](https://semver.org/lang/ja/) に従います。

## [Unreleased]

### Changed

- ソースコードから使う Windows の手順に、uv の確認・PATH の登録・仮想環境の作成を追記（`docs/source/windows.md`）

### Added

- GitHub の Sponsor ボタン（Buy Me a Coffee、`.github/FUNDING.yml`）

## [1.0.0] - 2026-12-08

最初の公開版。

### Fixed

公開前のコードレビューで見つけた不具合を修正（詳細は `docs/review/2026-12-08/code-review.md`）。

- 分離中に別の曲を開く・アプリを閉じると落ちることがある
- 同じ名前の別の曲が、分離結果と設定を上書きする（`曲名 (2)` に分けて保存）
- 再生前のシークや A / B が効かない。最後まで聴いた曲が末尾から始まる
- ダイアログの表示中や書き出し中に次の曲へ進み、例外や取り違えが起きる
- 高品質版を裏で作成中のモード切り替えで、作り直しになる・指定と違う版に切り替わる
- 書き出しで、選んだ形式にならない・確認なしで上書きする
- そのほか、読み込みの中止・まとめて分離・ログ画面・壊れた保存データの扱いなど

### Added

- モードプリセット（通常 / カラオケ / ギター / ピアノ / ベース / ドラム）: 分離モードの左のプルダウンで、用途に合わせてパートの音量をまとめて切り替える。背景と枠は選んだプリセットの色になる。カラオケはボーカル -6 dB・ドラム +6 dB、楽器はその楽器 +6 dB・ほか -6 dB
- 実行ファイル版の配布を前提にした手順に変更。ソースコードから使う手順は `docs/source/` に分離し、ビルド手順を `docs/agent/build.md` に追加
- プレイリスト（画面右側）: 曲の追加・並べ替え・前後の曲・リピート（1 曲 / 全曲）。曲が終わったら次の曲を自動で再生
- まとめて分離: プレイリストの未分離の曲を裏で 1 曲ずつ分離（前面の分離中は待つ・中止可）
- キー変更（半音単位で ±6）。書き出しにも反映できる
- ループ前の間（1〜4 秒）とカウント音
- 区間に名前を付けて保存・呼び出し（曲ごと）
- 最近開いた曲（［開く］の ▾）
- レベルメーターを左右（L / R）の 2 本に
- 画面構成を変更: 左に再生エリア、右にプレイリスト。フェーダーは［ミックス］で開閉し、閉じているときはパートの消音ボタンを表示
- 確認ダイアログの Yes / No を日本語表示に
- CPU / GPU の切り替え（画面右下の［処理］）。NVIDIA・Intel の GPU が使えるときは、起動時に一度だけ切り替えを確認する
- ログの記録と、アプリ内の閲覧画面（右下の［ログ］）。コピーとフォルダを開くこともできる
- Intel Arc の GPU（XPU）での分離（任意の追加設定・実機未検証）
- 配布版を作るための PyInstaller 設定（`packaging/`）。配布版はログを `mu-mix.log` に残す
- スタート画面: ロゴ・バージョン・説明・使い方のスライド、ヘルプ（GitHub）と［曲を開く］。背景をぼかして表示。F1 か左上のロゴで再表示
- 保存データの整理（［データ整理…］）: 分離した音声を曲ごとに選んで削除。書き出したファイルは残す
- README に macOS 実機の画面写真を掲載
- Windows 10 / 11 対応と Windows 用セットアップ手順（`docs/setup/install-windows.md`）
- GitHub Actions による Ubuntu / Windows / macOS の自動テスト
- アイコンとヘッダー画像（`docs/icons/`: SVG・各サイズ PNG・ICNS・ICO）。README のヘッダーとアプリのウィンドウアイコンに設定
- 診断コマンド `mu-mix-diagnose`（環境・GPU・音声デバイス・再生テスト・分離速度をまとめて表示）と、M5 の Mac 確認チェックリスト
- M4: 段階モード（既定）。高速版ですぐ使い始め、裏で作った高品質版に再生を止めずに切り替え
  - 裏の処理は torch のスレッド数を絞り、再生を邪魔しにくくする。キャンセル可
- M4: 書き出し（WAV 24bit / MP3 / FLAC）。速度の反映・A-B ループ区間だけの書き出しに対応
- M4: 曲ごとの設定（フェーダー・ミュート・ソロ・速度・ループ・位置）を `project.json` に自動保存・復元。［リセット］ボタン
- `mu-mix-play --render` が MP3/FLAC と `--start/--end` に対応
- M4 設計書（`docs/agent/design-m4-stage-export-project.md`）
- M3: GUI アプリ `mu-mix`（PySide6）
  - ダークテーマのミキサー卓風画面: パートごとの色、メーター付き縦フェーダー、M/S、マスター
  - 波形表示（クリックでシーク、ドラッグで A-B ループ区間）、再生バー（速度スライダー・ループ）
  - 曲を開く（ダイアログ・ドラッグ＆ドロップ）、分離モード選択（高速・高品質）、進捗・残り時間・キャンセル
  - キーボード操作（Space・←→・Home・L・[ ]）
  - `MU_MIX_AUDIO=null` で音声デバイスなしでも動かせる NullStream、画面確認用 `scripts/screenshot.py`
- M3 設計書（`docs/agent/design-m3-gui.md`）
- M2: リアルタイム再生エンジンと試聴 CLI `mu-mix-play`
  - パートごとの音量（-∞〜+12 dB）・ミュート・ソロ、マスター音量、リミッター
  - 音程を変えない再生速度変更（50〜150%、自作ストリーミング WSOLA。100% は素通し）
  - A-B ループ（継ぎ目は 10 ms クロスフェード）、シーク
  - 先読みスレッド + リングバッファ方式の再生（sounddevice）。`--render` で WAV 書き出し
- M2 設計書（`docs/agent/design-m2-mixer.md`）
- M1: 音源分離 CLI `mu-mix-separate`。htdemucs_6s で 6 パートに分離し、パートごとに 24bit WAV で保存
  - 分離モード `fast` / `hq`、デバイス自動選択（MPS → CUDA → CPU、MPS 失敗時は CPU でやり直し）
  - 進捗バー・Ctrl+C での中断、`manifest.json` による保存済みステムの再利用（`--force` で再分離）
  - WAV / MP3 / FLAC / AIFF を soundfile で、M4A / AAC を ffmpeg で読み込み。15 分を超える曲は拒否
- M1 設計書（`docs/agent/design-m1-separation.md`）と macOS インストール手順（`docs/setup/install-macos.md`）
- pytest のテスト一式（実モデルを使うテストは `-m slow`）

### Fixed

- macOS のアプリのビルドが失敗する（`mu-mix.icns` の中身が 16px の PNG だった）
- macOS の `.app` を Finder から起動すると、Homebrew の ffmpeg が見つからず M4A を開けない
- 長い曲名や保存先のパスでウィンドウが横に広がる問題（「…」で省略表示）
- GUI: ワーカーの完了通知（ラムダ）がワーカースレッドで実行されることがあった問題。メインスレッドの中継 `Worker.events` 経由に変更

### Changed

- ［リセット］を再生バーのループの右に移動。ボタン名の「…」を削除（日本語フォントで「・・・」に見えるため）
- 手順書の動線を整理: OS ごとのインストール（macOS / Windows / Linux）→ 使い方 → 困ったとき。README に「はじめての方へ」を追加

- README を公開向けに全面改訂（概要・機能・セットアップ・構成・技術スタック・免責事項など）。clone を HTTPS に

- ドキュメントを `docs/agent`（要件・設計）、`docs/setup`、`docs/review`、`docs/archive` に整理
- 要件定義書 v1.0（`docs/agent/requirements.md`）: 分離モード 3 種、再生速度変更・A-B ループ、縦フェーダーの画面デザイン要件
- README / LICENSE (MIT) / SECURITY.md / CHANGELOG.md / CLAUDE.md / `.claude` 設定
