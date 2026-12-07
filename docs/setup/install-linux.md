# インストール（Linux）

[README に戻る](../../README.md) ｜ 他の OS: [macOS](install-macos.md) ・ [Windows](install-windows.md)

> [!NOTE]
> Linux の実機で、画面と音を確認した記録はまだありません。分離は CPU で行います。

## 必要なもの

64bit の Linux（デスクトップ環境あり。aarch64 版は Ubuntu 24.04 / Debian 13 以降など、glibc 2.39 以上）、メモリ 8 GB 以上、ディスクの空き 3 GB 以上。Python などを別に入れる必要はありません。

## インストール

1. 自分のパソコンの種類を確かめます（`x86_64` か `aarch64`）。

```bash
uname -m
```

2. [Releases](https://github.com/YukiShima1010/mu-mix/releases) から、種類が合う `mu-mix-（版）-linux-（種類）.tar.gz` をダウンロードします。
3. ダウンロードしたフォルダで展開します。

```bash
tar xzf mu-mix-*-linux-*.tar.gz
```

4. 音と画面に必要なライブラリを入れます（Ubuntu / Debian / Raspberry Pi OS）。M4A を開かないなら `ffmpeg` は不要です。

```bash
sudo apt install libportaudio2 libxcb-cursor0 ffmpeg
```

## 起動する

```bash
./mu-mix/mu-mix
```

最初に曲を開いたときだけ、AI モデル（約 55 MB）をダウンロードします。

画面が開いたらインストール完了です。次は **[使い方](usage.md)** へ。
うまくいかないときは **[困ったとき](troubleshooting.md)** を見てください。

> Raspberry Pi など CPU の性能が低いパソコンでは、分離にとても時間がかかります（Raspberry Pi 5 では 4 分の曲で 30 分以上が目安）。

## 新しい版にする

新しい tar.gz を展開して、古い `mu-mix` フォルダと入れ替えます。分離した音声と設定は残ります。
