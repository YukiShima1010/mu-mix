# Changelog

このプロジェクトの主な変更点を記録します。
形式は [Keep a Changelog](https://keepachangelog.com/ja/1.1.0/) に、
バージョン番号は [Semantic Versioning](https://semver.org/lang/ja/) に従います。

## [Unreleased]

### Added

- M1: 音源分離 CLI `mu-mix-separate`。htdemucs_6s で 6 パートに分離し、パートごとに 24bit WAV で保存
  - 分離モード `fast` / `hq`、デバイス自動選択（MPS → CUDA → CPU、MPS 失敗時は CPU でやり直し）
  - 進捗バー・Ctrl+C での中断、`manifest.json` による保存済みステムの再利用（`--force` で再分離）
  - WAV / MP3 / FLAC / AIFF を soundfile で、M4A / AAC を ffmpeg で読み込み。15 分を超える曲は拒否
- M1 設計書（`docs/agent/design-m1-separation.md`）と macOS インストール手順（`docs/setup/install-macos.md`）
- pytest のテスト一式（実モデルを使うテストは `-m slow`）

### Changed

- ドキュメントを `docs/agent`（要件・設計）、`docs/setup`、`docs/review`、`docs/archive` に整理
- 要件定義書 v1.0（`docs/agent/requirements.md`）: 分離モード 3 種、再生速度変更・A-B ループ、縦フェーダーの画面デザイン要件
- README / LICENSE (MIT) / SECURITY.md / CHANGELOG.md / CLAUDE.md / `.claude` 設定
