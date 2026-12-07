# ソースコードから使う（macOS）

[README に戻る](../../README.md) ｜ [ソースコードから使う（共通）](README.md) ｜ 他の OS: [Windows](windows.md) ・ [Linux](linux.md)

> ふつうに使うだけなら、[実行ファイル版](../setup/install-macos.md)が簡単です。

## 必要なもの

| もの | 確認・入手方法 |
| --- | --- |
| Mac（Apple Silicon 推奨）、メモリ 8 GB 以上 | Apple メニュー →「この Mac について」 |
| ディスクの空き 3 GB 以上 | PyTorch 約 1 GB + AI モデル約 55 MB + 分離した音声 |
| Homebrew | <https://brew.sh/ja/> |
| Git | `xcode-select --install` で入ります |

## インストール

「ターミナル」（アプリケーション → ユーティリティ）を開き、上から 1 つずつ実行します。

```bash
brew install uv ffmpeg
```

```bash
git clone https://github.com/YukiShima1010/mu-mix.git
```

```bash
cd mu-mix
```

```bash
uv sync
```

`uv sync` は初回だけ数分かかります。Python 本体も自動で用意されます。

## 起動する

```bash
uv run mu-mix
```

> [!IMPORTANT]
> `uv run ...` は **mu-mix のフォルダの中で**実行します。次にターミナルを開いたときは、先に `cd mu-mix` してください。

画面が開いたらインストール完了です。次は **[使い方](../setup/usage.md)** へ。
うまくいかないときは **[困ったとき](../setup/troubleshooting.md)** を見てください。
