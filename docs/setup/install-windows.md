# インストール（Windows）

[README に戻る](../../README.md) ｜ 他の OS: [macOS](install-macos.md) ・ [Linux](install-linux.md)

## 必要なもの

| もの | 備考 |
| --- | --- |
| Windows 10 / 11（64bit の Intel / AMD） | ARM 版 Windows は未対応です |
| メモリ 8 GB 以上 | |
| ディスクの空き 3 GB 以上 | アプリ・AI モデル・分離した音声 |

Python などを別に入れる必要はありません。

## インストール

1. [Releases](https://github.com/YukiShima1010/mu-mix/releases) から、`mu-mix-（版）-windows-x64.zip` をダウンロードします。
2. ダウンロードした zip を右クリックして「すべて展開」を選びます。
3. 展開してできた `mu-mix` フォルダを、好きな場所に置きます。

## 起動する

`mu-mix` フォルダの中の **`mu-mix.exe`** をダブルクリックします。

- 初回に「Windows によって PC が保護されました」と出たら、［詳細情報］→［実行］を押します（署名していないアプリに出る表示です）。
- `mu-mix.exe` は、同じフォルダの `_internal` と一緒でないと動きません。デスクトップに置きたいときは、右クリックからショートカットを作ります。
- 最初に曲を開いたときだけ、AI モデル（約 55 MB）をダウンロードします。

画面が開いたらインストール完了です。次は **[使い方](usage.md)** へ。
うまくいかないときは **[困ったとき](troubleshooting.md)** を見てください。

## M4A の曲を開く（任意）

M4A / AAC を開くには ffmpeg が必要です（WAV / MP3 / FLAC / AIFF は不要）。PowerShell で次を実行してから、mu-mix を起動し直します。

```powershell
winget install --id Gyan.FFmpeg -e
```

## 新しい版にする

新しい zip をダウンロードして展開し、古い `mu-mix` フォルダと入れ替えます。分離した音声と設定は残ります。

## GPU を使う

この実行ファイルは CPU で分離します。NVIDIA・Intel Arc の GPU を使いたい場合は、[ソースコードから使う（Windows）](../source/windows.md)の手順でインストールしてください。
