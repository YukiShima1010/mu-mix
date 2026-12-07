# ソースコードから使う（Linux）

[README に戻る](../../README.md) ｜ [ソースコードから使う（共通）](README.md) ｜ 他の OS: [macOS](macos.md) ・ [Windows](windows.md)

> ふつうに使うだけなら、[実行ファイル版](../setup/install-linux.md)が簡単です。

> [!NOTE]
> Ubuntu で自動テストは通っていますが、Linux の実機で画面と音を確認した記録はまだありません。
> 手順は Ubuntu / Debian / Raspberry Pi OS（64bit）向けです。分離は CPU で行います。

## 必要なもの

メモリ 8 GB 以上、ディスクの空き 3 GB 以上、デスクトップ環境。

## インストール

```bash
sudo apt update
```

```bash
sudo apt install git curl ffmpeg libportaudio2 libxcb-cursor0
```

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

ここでターミナルを開き直してから、続けます。

```bash
git clone https://github.com/YukiShima1010/mu-mix.git
```

```bash
cd mu-mix
```

```bash
uv sync
```

## 起動する

```bash
uv run mu-mix
```

> [!IMPORTANT]
> `uv run ...` は **mu-mix のフォルダの中で**実行します。次にターミナルを開いたときは、先に `cd mu-mix` してください。

画面が開いたらインストール完了です。次は **[使い方](../setup/usage.md)** へ。
うまくいかないときは **[困ったとき](../setup/troubleshooting.md)** を見てください。

> Raspberry Pi など CPU の性能が低いパソコンでは、分離にとても時間がかかります（Raspberry Pi 5 では 4 分の曲で 30 分以上が目安）。
