# CLAUDE.md

このリポジトリで作業する Claude Code 向けの指示です。

## プロジェクト概要

mu-mix: 曲を AI（Demucs `htdemucs_6s`）で 6 パートに分離し、PySide6 の GUI で
再生しながらパートごとの音量を調整できる macOS 向けデスクトップアプリ。
仕様の正は [docs/requirements.md](docs/requirements.md)。要件 ID（F-01, M-02 など）で参照する。

## 技術スタック

- Python 3.11〜3.12 / パッケージ管理は uv
- 音源分離: demucs（PyTorch。macOS は MPS → CPU フォールバック）
- GUI: PySide6
- 再生: sounddevice + NumPy（コールバックで各ステムにゲインを掛けて合成 → 速度変更 → マスター）
- 速度変更（音程維持）: audiotsm 候補（M2 で決定）。GPL のライブラリ（Rubber Band, pedalboard 等）は使わない
- 入出力: soundfile（M4A は ffmpeg）
- テスト: pytest / Lint・整形: ruff

## 構成

```
src/mu_mix/
├── app.py         # 起動処理
├── gui/           # PySide6 の画面
├── separation/    # 分離エンジン（インターフェース + Demucs 実装）
├── audio/         # 読み書き・リアルタイムミキサー
└── project.py     # project.json
tests/
docs/requirements.md
```

## コマンド

```bash
uv sync              # 依存関係のインストール
uv run mu-mix        # 起動
uv run pytest        # テスト
uv run ruff check .  # Lint
uv run ruff format . # 整形
```

## 開発ルール

- 想定マシンは Apple Silicon・メモリ 8 GB。15 分の曲で 6 ステムを扱ってもメモリに収まるよう設計する。
- 開発機は Linux（Raspberry Pi 5）、利用者は macOS。OS 依存の処理（MPS、音声デバイス、パス）は分岐を明示し、Linux でもロジックとテストが動くようにする。
- GUI スレッドで重い処理をしない。分離は QThread 等のワーカー、再生は sounddevice のコールバックで行う。
- 音声コールバック内ではメモリ確保・ロック待ち・ログ出力をしない。
- GUI 以外のロジックには pytest のテストを書く。テストでは短い合成波形を使い、AI モデルのダウンロードを伴うテストは `@pytest.mark.slow` で分ける。
- 分離エンジンは `separation/` のインターフェース越しに使い、GUI から demucs を直接呼ばない。
- 画面の文言は日本語。コード中の識別子は英語、コメントは日本語で可。
- 変更したら CHANGELOG.md の `[Unreleased]` に追記する。
- 音声ファイル・分離結果・モデルファイルはコミットしない（.gitignore 済み）。
