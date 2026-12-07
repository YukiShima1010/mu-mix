# mu-mix

曲をパートごと（ボーカル / ドラム / ベース / ギター / ピアノ / その他）に AI で分離し、
**再生しながら各パートの音量を自由に上げ下げできる** macOS 向けデスクトップアプリです。

> **ステータス:** 要件定義中（まだ動くコードはありません）。
> 仕様は [docs/requirements.md](docs/requirements.md) を参照してください。

## できること（予定）

- 音声ファイル（WAV / MP3 / FLAC / M4A / AIFF）を開く
- AI（Demucs `htdemucs_6s`）で 6 パートに分離し、パートごとに WAV ファイルとして保存
- ミキサー画面で再生しながら、パートごとに音量・ミュート・ソロを操作
- 好きな音量バランスで 1 つのファイルに書き出し

## 動作環境（予定）

- macOS（Apple Silicon 推奨。GPU を使って高速に分離します）
- Python 3.11〜3.12
- ディスク空き 3 GB 以上（PyTorch と AI モデル）
- ffmpeg（M4A を読む場合）: `brew install ffmpeg`

## インストール（予定）

```bash
git clone git@github.com:YukiShima1010/mu-mix.git
cd mu-mix
uv sync
uv run mu-mix
```

## 注意

- ギター・ピアノの分離精度は、ボーカル・ドラム・ベースより低めです。
- 分離した音源は私的利用の範囲でお使いください。

## ライセンス

[MIT](LICENSE)
