# CLAUDE.md

このリポジトリで作業する Claude Code 向けの指示です。

## プロジェクト概要

mu-mix: 曲を AI（Demucs `htdemucs_6s`）で 6 パートに分離し、PySide6 の GUI で
再生しながらパートごとの音量を調整できる macOS / Windows / Linux 向けデスクトップアプリ。
仕様の正は [docs/agent/requirements.md](docs/agent/requirements.md)。要件 ID（F-01, M-02 など）で参照する。
作業を始める前に `docs/agent/` の要件定義書と、該当マイルストーンの設計書（`design-m*.md`）を読む。

## ドキュメントの置き場所

| フォルダ | 置くもの |
| --- | --- |
| `docs/agent/` | 要件定義書・設計書（開発の正）。新しいマイルストーンに着手したら `design-m<N>-<対象>.md` を書く |
| `docs/setup/` | 実行ファイル版のインストール・使い方の手順（利用者向け） |
| `docs/source/` | ソースコードから使う手順（GPU の利用・コマンド） |
| `docs/review/` | レビュー・動作確認の記録（`YYYY-MM-DD/<対象>.md`） |
| `docs/archive/` | 役目を終えた文書（先頭にアーカイブ日・理由・後継文書を書く） |

詳しくは [docs/README.md](docs/README.md)。

## 技術スタック

- Python 3.11〜3.13（開発は 3.12、`.python-version`）/ パッケージ管理は uv
- 音源分離: demucs 4.1+（PyTorch。macOS は MPS → CPU フォールバック）。モデルは初回に HuggingFace Hub から取得
- PyTorch: Linux は CPU 版インデックス（`pyproject.toml` の `[tool.uv.sources]`）、Apple Silicon は PyPI 版 2.5 以上
- GUI: PySide6-Essentials（アドオンなしの軽量版）。ダークテーマ・カスタム描画のフェーダー
- 再生: sounddevice + NumPy（コールバックで各ステムにゲインを掛けて合成 → 速度変更 → マスター）
- 速度変更（音程維持）: 自作ストリーミング WSOLA（`audio/timestretch.py`）。GPL のライブラリ（Rubber Band, pedalboard, pytsmod 等）は使わない
- 入出力: soundfile（M4A は ffmpeg）
- テスト: pytest / Lint・整形: ruff

## 構成

```
src/mu_mix/
├── cli.py              # mu-mix-separate（M1）
├── play_cli.py         # mu-mix-play 試聴 CLI（M2）
├── pipeline.py         # 読み込み → 分離 → 保存の共通入口（CLI・GUI 共用）
├── stems.py            # ステムの保存先・manifest.json・再利用判定
├── project.py          # 曲ごとの設定 project.json（P-01）
├── cache.py            # 分離結果の一覧と削除（E-05。自分で作ったファイルだけ消す）
├── prefs.py            # アプリ全体の設定（CPU / GPU・最近の曲・プレイリスト・画面の状態）
├── presets.py          # モードプリセット（M-16）
├── gpu_hardware.py     # Windows の GPU 名の取得（S-10）
├── applog.py           # ログの保存先・設定・配布版の出力差し替え（L-01〜L-04）
├── audio/
│   ├── io.py           # 読み込み（soundfile → ffmpeg）・WAV 保存
│   ├── mixer.py        # MixerState（dB・ミュート・ソロ・マスター）、load_stems
│   ├── transport.py    # 再生位置・シーク・A-B ループ（ループ前の間）・合成
│   ├── timestretch.py  # ストリーミング WSOLA・キー変更用のリサンプラー
│   ├── limiter.py      # マスターのリミッター
│   ├── renderer.py     # 上をつなぐ純粋な処理（書き出しにも使う）
│   ├── export.py       # ミックスの書き出し（WAV/MP3/FLAC、速度・区間）
│   └── player.py       # レンダースレッド + リングバッファ + sounddevice
├── separation/
│   ├── base.py         # Separator プロトコル・パート名・分離モード
│   └── demucs_engine.py# Demucs 実装（torch を import するのはここだけ）
├── gui/                # PySide6 の画面（M3）
│   ├── app.py          # mu-mix の起動
│   ├── main_window.py  # 全体の配置と接続
│   ├── fader.py        # メーター付き縦フェーダー（paintEvent）
│   ├── channel_strip.py / waveform.py / transport_bar.py
│   ├── workers.py      # QThread で分離・読み込み・書き出し（Worker.events で結果を受ける）
│   ├── export_dialog.py
│   ├── start_overlay.py  # スタート画面（背景ぼかし + カード）
│   ├── cache_dialog.py   # 保存データの整理
│   ├── log_dialog.py     # ログの閲覧
│   ├── playlist_panel.py # プレイリスト（M6）
│   ├── preset_combo.py   # モードプリセットのプルダウン（M7）
│   └── theme.py        # 色・QSS
tests/                  # conftest.py に FakeSeparator
packaging/              # 配布版の PyInstaller 設定と起動口（作り方は docs/agent/build.md）
docs/agent/ setup/ source/ review/ archive/
```

## コマンド

```bash
uv sync              # 依存関係のインストール
uv run mu-mix [song.mp3]        # GUI（M3）
uv run mu-mix-separate song.mp3  # 分離 CLI（M1）
uv run mu-mix-diagnose          # 環境・速度の診断（Mac 確認用）
uv run mu-mix-play ~/Music/mu-mix/song/fast  # 試聴 CLI（M2。--render out.wav で書き出し）
uv run pytest        # テスト（重いテストは除外）
uv run pytest -m slow  # 実モデルでの分離テスト（初回はモデルをダウンロード）
uv run ruff check .  # Lint
uv run ruff format . # 整形
```

## 開発ルール

- 想定マシンは Apple Silicon・メモリ 8 GB。15 分の曲で 6 ステムを扱ってもメモリに収まるよう設計する。
- 開発機は Linux（Raspberry Pi 5）、利用者は macOS と Windows。OS 依存の処理（MPS/CUDA、音声デバイス、パス、フォント）は分岐を明示し、Linux でもロジックとテストが動くようにする。
- Windows と macOS は手元で試せないので、push 後に GitHub Actions（`.github/workflows/test.yml`）の 3 OS の結果を確認する。
- Windows 向けの注意: テキストの読み書き・外部コマンドの出力は `encoding="utf-8"` を指定する。CLI の `main` では `make_output_safe()` を呼ぶ。ファイル名は `stems.safe_name()` を通す。
- 開発機で GUI を確認するときは `QT_QPA_PLATFORM=offscreen MU_MIX_AUDIO=null uv run python scripts/screenshot.py out.png [幅x高さ]` で画像にして見る。`MU_MIX_AUDIO=null` は音声デバイスの代わりに実時間で進む偽ストリームを使う。
- GUI のテストは pytest-qt（offscreen は conftest.py で自動設定）。ダイアログは monkeypatch で差し替える。
- ワーカーの結果は必ず `worker.events` のシグナルで受ける。`worker.job` のシグナルにラムダを直接つなぐと、ワーカースレッドで実行されてしまう（M4 で直した不具合）。
- GUI スレッドで重い処理をしない。分離は QThread 等のワーカー、再生は sounddevice のコールバックで行う。
- 中止した処理を GUI スレッドで `wait()` しない。`MainWindow._retire()` に渡す（固まる・動いている QThread を破棄すると落ちる）。
- 保存先のフォルダは `stems.song_dir()` で決める（同じ名前の曲がある）。
- main には直接 push しない。ブランチを切って PR を出す。
- 音声コールバック内ではメモリ確保・ロック待ち・ログ出力をしない。コールバックはリングバッファからコピーするだけ（`audio/player.py`）。
- 開発機（Pi）ではスピーカー再生を確認できない。音の確認は `mu-mix-play --render` で WAV に書き出して行い、テストでは偽ストリームを使う。
- GUI 以外のロジックには pytest のテストを書く。テストでは短い合成波形を使い、AI モデルのダウンロードを伴うテストは `@pytest.mark.slow` で分ける。
- 分離エンジンは `separation/` のインターフェース越しに使い、GUI から demucs を直接呼ばない。
- 画面の文言は日本語。コード中の識別子は英語、コメントは日本語で可。
- 変更したら CHANGELOG.md の `[Unreleased]` に追記する。
- 音声ファイル・分離結果・モデルファイルはコミットしない（.gitignore 済み）。
