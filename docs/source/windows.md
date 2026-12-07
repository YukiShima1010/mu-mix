# ソースコードから使う（Windows）

[README に戻る](../../README.md) ｜ [ソースコードから使う（共通）](README.md) ｜ 他の OS: [macOS](macos.md) ・ [Linux](linux.md)

> ふつうに使うだけなら、[実行ファイル版](../setup/install-windows.md)が簡単です。

## 必要なもの

| もの | 備考 |
| --- | --- |
| Windows 10 / 11（64bit の Intel / AMD） | ARM 版 Windows は未対応です |
| メモリ 8 GB 以上 | |
| ディスクの空き 3 GB 以上 | PyTorch・AI モデル・分離した音声 |

NVIDIA の GPU が無くても動きます（その場合は CPU で分離するので、時間がかかります）。

## インストール

スタートメニューで「PowerShell」を開き、上から 1 つずつ実行します。

```powershell
winget install --id astral-sh.uv -e
```

```powershell
winget install --id Git.Git -e
```

```powershell
winget install --id Gyan.FFmpeg -e
```

ここで **PowerShell をいったん閉じて開き直して**から、続けます。

```powershell
git clone https://github.com/YukiShima1010/mu-mix.git
```

```powershell
cd mu-mix
```

```powershell
uv sync
```

`uv sync` は初回だけ数分かかります。Python 本体も自動で用意されます。

## 起動する

```powershell
uv run mu-mix
```

> [!IMPORTANT]
> `uv run ...` は **mu-mix のフォルダの中で**実行します。次に PowerShell を開いたときは、先に `cd mu-mix` してください。

画面が開いたらインストール完了です。次は **[使い方](../setup/usage.md)** へ。
うまくいかないときは **[困ったとき](../setup/troubleshooting.md)** を見てください。

## NVIDIA の GPU を使う（任意・開発者は未検証）

GPU を使うと分離が速くなります。NVIDIA の新しめのドライバーが必要です。

```powershell
uv pip install --reinstall torch --index-url https://download.pytorch.org/whl/cu130
```

そのあとは **`--no-sync` を付けて**起動します（付けないと CPU 版に戻ります）。

```powershell
uv run --no-sync mu-mix
```

起動すると「CPU から GPU に切り替えますか？」と確認するので、「GPU に切り替える」を選びます。あとから画面右下の［処理］でも切り替えられます。

GPU が使えているかは、次のコマンドの「CUDA」の行で確認できます。

```powershell
uv run --no-sync mu-mix-diagnose --quick
```

## Intel Arc の GPU を使う（任意・開発者は未検証）

対象は Arc グラフィックス（Core Ultra 内蔵の Arc を含む）です。[Intel のグラフィックスドライバー](https://www.intel.com/content/www/us/en/developer/articles/tool/pytorch-prerequisites-for-intel-gpu.html)を新しくしてから、mu-mix のフォルダで実行します。

```powershell
uv pip install --reinstall torch --index-url https://download.pytorch.org/whl/xpu
```

そのあとは **`--no-sync` を付けて**起動します（付けないと CPU 版に戻ります）。

```powershell
uv run --no-sync mu-mix
```

起動すると「CPU から GPU に切り替えますか？」と確認するので、「GPU に切り替える」を選びます。あとから画面右下の［処理］でも切り替えられます。

GPU が使えているかは、次のコマンドの「XPU」の行か、アプリの［ログ］の「分離完了: デバイス」で確認できます。

```powershell
uv run --no-sync mu-mix-diagnose --quick
```

元に戻すときは `uv sync` を実行します。
