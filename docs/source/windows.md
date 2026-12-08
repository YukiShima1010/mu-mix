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

### 1. uv を入れる（入っていなければ）

```powershell
uv --version
```

バージョンが表示されたら、この手順は飛ばします。「認識されません」と出たら、次を実行します。

```powershell
winget install --id astral-sh.uv -e
```

`winget` が使えない場合は、代わりに uv 公式のインストーラーを使います。

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

入れたあとは、**PowerShell を閉じて開き直して**から `uv --version` で確認します（VS Code のターミナルは、VS Code ごと再起動します）。

それでも「認識されません」と出る場合は、PATH に直接登録します。1 つ目で登録し、2 つ目で今の画面にも反映します。

```powershell
[Environment]::SetEnvironmentVariable("Path", "$env:USERPROFILE\.local\bin;" + [Environment]::GetEnvironmentVariable("Path", "User"), "User")
```

```powershell
$env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
```

新しい画面でも認識されない場合は、Windows を再起動してください。

### 2. Git と ffmpeg を入れる（入っていなければ）

```powershell
winget install --id Git.Git -e
```

```powershell
winget install --id Gyan.FFmpeg -e
```

ここで **PowerShell をいったん閉じて開き直して**から、続けます。

### 3. mu-mix をダウンロードする

```powershell
git clone https://github.com/YukiShima1010/mu-mix.git
```

```powershell
cd mu-mix
```

### 4. 仮想環境を作る

mu-mix 専用の Python 環境を、フォルダ内の `.venv` に作ります。Python 本体が無ければ自動で用意されます。

```powershell
uv venv --python 3.12
```

```powershell
uv sync
```

`uv sync` は、仮想環境に必要なライブラリを入れます。初回だけ数分かかります。
`uv run` を使うので、仮想環境の有効化（activate）は不要です。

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
