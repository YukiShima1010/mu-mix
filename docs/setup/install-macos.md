# インストール手順（macOS）

mu-mix を Mac にインストールして、曲をパートごとに分離するまでの手順です。

> **現在できること（M1）:** ターミナルのコマンドで曲を 6 パートに分けて WAV で保存する。
> 再生しながら音量を調整する画面（GUI）は M3 で追加予定です。

## 1. 必要なもの

| もの | 確認・入手方法 |
| --- | --- |
| Apple Silicon の Mac（M1 以降）、メモリ 8 GB 以上 | Apple メニュー →「この Mac について」 |
| ディスク空き 3 GB 以上 | PyTorch 約 1 GB + AI モデル約 55 MB + 分離した音声 |
| Homebrew | <https://brew.sh/ja/> |
| Git | `xcode-select --install` で入る |

## 2. ツールのインストール

ターミナル（アプリケーション → ユーティリティ → ターミナル）で実行します。

```bash
brew install uv ffmpeg
```

- `uv`: Python と依存ライブラリを管理するツール。Python 本体も uv が自動で用意します。
- `ffmpeg`: M4A（AAC）などを読むのに使います。

## 3. mu-mix のダウンロードとセットアップ

```bash
git clone git@github.com:YukiShima1010/mu-mix.git
```

```bash
cd mu-mix
```

```bash
uv sync
```

`uv sync` は初回だけ数分かかります（PyTorch のダウンロード）。

> リポジトリは private です。クローンできない場合は、オーナーに GitHub アカウントを招待してもらってください。

## 4. 曲を分離する

```bash
uv run mu-mix-separate ~/Music/song.mp3
```

- 初回だけ AI モデル（約 55 MB）を HuggingFace からダウンロードします。
- 分離結果は `~/Music/mu-mix/<曲名>/fast/` に、パートごとの WAV ファイルとして保存されます。
- 同じ曲をもう一度実行すると、保存済みのファイルを再利用してすぐ終わります。

### よく使うオプション

| やりたいこと | コマンド |
| --- | --- |
| 高品質で分離する（時間は数倍） | `uv run mu-mix-separate song.mp3 --mode hq` |
| 保存先を変える | `uv run mu-mix-separate song.mp3 --out ~/Desktop/stems` |
| 分離し直す | `uv run mu-mix-separate song.mp3 --force` |
| GPU を使わず CPU で動かす | `uv run mu-mix-separate song.mp3 --device cpu` |
| 途中でやめる | `Ctrl + C` |

## 5. うまくいかないとき

| 症状 | 対処 |
| --- | --- |
| `この形式を読むには ffmpeg が必要です` | `brew install ffmpeg` |
| `曲が長すぎます` | 15 分以内の曲にしてください |
| `mps での分離に失敗したため CPU でやり直します` と出る | GPU で動かない処理があったため CPU に切り替えました。時間はかかりますが結果は同じです。毎回出る場合は開発者に知らせてください |
| 動作が極端に遅い | 他のアプリを閉じてメモリを空けてください。`-v` を付けると詳細が出ます |

## 6. 動作確認のお願い（開発者向けの報告）

次の結果を教えてもらえると、速度の調整に使えます。

```bash
time uv run mu-mix-separate ~/Music/song.mp3 --force
```

- 曲の長さ
- 表示された「デバイス」（`mps` なら GPU を使えています）
- 最後に出る `real` の時間
