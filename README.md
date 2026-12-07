# mu-mix

曲をパートごと（ボーカル / ドラム / ベース / ギター / ピアノ / その他）に AI で分離し、
**再生しながら各パートの音量を自由に上げ下げできる** macOS 向けデスクトップアプリです。

> **ステータス:** M4 完了。機能はひととおりそろいました。Mac での動作確認（M5）を経て v1.0.0 にする予定です。

![画面](docs/agent/images/m4-main.png)
> 仕様は [docs/agent/requirements.md](docs/agent/requirements.md) を参照してください。

## できること（予定）

- 音声ファイル（WAV / MP3 / FLAC / M4A / AIFF）を開く
- AI（Demucs `htdemucs_6s`）で 6 パートに分離し、パートごとに WAV ファイルとして保存
  - 分離モード: 段階（高速版ですぐ使い始め、裏で作った高品質版に自動で切り替え）/ 高速 / 高品質
- ミキサー卓風の縦フェーダー画面で、再生しながらパートごとに音量・ミュート・ソロを操作
- 楽器練習向け: 音程を変えずに再生速度を変更（50%〜150%）、A-B 区間ループ
- 好きな音量バランスで書き出し（WAV / MP3 / FLAC、速度の反映・ループ区間だけも可）
- 曲ごとの設定（フェーダー・速度・ループ）を自動で保存し、次に開いたとき復元
- 好きな音量バランスで 1 つのファイルに書き出し

## 動作環境（予定）

- macOS（Apple Silicon 推奨・メモリ 8 GB 以上。GPU を使って高速に分離します）
- 曲の長さは 15 分まで
- Python 3.11〜3.13（uv が自動で用意します）
- ディスク空き 3 GB 以上（PyTorch 約 1 GB と AI モデル約 55 MB、分離した音声）
- ffmpeg（M4A を読む場合）: `brew install ffmpeg`

## インストールと使い方

手順は [docs/setup/install-macos.md](docs/setup/install-macos.md) を参照してください。最短手順:

```bash
brew install uv ffmpeg
git clone git@github.com:YukiShima1010/mu-mix.git
cd mu-mix
uv sync
uv run mu-mix
```

コマンドだけで使う場合:

```bash
uv run mu-mix-separate ~/Music/song.mp3
uv run mu-mix-play ~/Music/mu-mix/song/fast
```

分離結果は `~/Music/mu-mix/<曲名>/fast/` にパートごとの WAV で保存されます。
`mu-mix-play` では `bass -inf`（ベースを消す）、`speed 80`（80% の速さ）、`loop 30 45`（30〜45 秒を繰り返す）のようにコマンドで操作します。

## ドキュメント

| フォルダ | 中身 |
| --- | --- |
| [docs/agent/](docs/agent/) | 要件定義書・設計書 |
| [docs/setup/](docs/setup/) | インストール・使い方 |
| [docs/review/](docs/review/) | レビュー・動作確認の記録 |
| [docs/archive/](docs/archive/) | 古い文書 |

## 注意

- ギター・ピアノの分離精度は、ボーカル・ドラム・ベースより低めです。
- 分離した音源は私的利用の範囲でお使いください。

## ライセンス

本体は [MIT](LICENSE) です。主な依存ライブラリ:

| ライブラリ | ライセンス |
| --- | --- |
| demucs（モデル htdemucs_6s を含む） | MIT |
| PyTorch | BSD-3-Clause |
| sounddevice / PortAudio | MIT / MIT |
| PySide6（Qt for Python） | LGPL-3.0 |
| NumPy | BSD-3-Clause |
| soundfile / libsndfile | BSD-3-Clause / LGPL-2.1 |
| ffmpeg（別途インストール・外部コマンドとして呼び出し） | LGPL / GPL（ビルドによる） |
