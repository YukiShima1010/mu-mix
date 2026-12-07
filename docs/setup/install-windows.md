# インストール手順（Windows）

mu-mix を Windows にインストールして使うまでの手順です。Mac の方は [install-macos.md](install-macos.md) を見てください。

## 1. 必要なもの

| もの | 備考 |
| --- | --- |
| Windows 10 / 11（64bit の Intel / AMD） | ARM 版 Windows は未対応です |
| メモリ 8 GB 以上 | |
| ディスクの空き 3 GB 以上 | PyTorch・AI モデル・分離した音声（NVIDIA GPU を使う場合はさらに数 GB） |

> NVIDIA の GPU が無くても動きます。その場合は CPU で分離するので、時間がかかります。

## 2. ツールのインストール

スタートメニューで「PowerShell」を開き、1 つずつ実行します。

```powershell
winget install --id astral-sh.uv -e
```

```powershell
winget install --id Git.Git -e
```

```powershell
winget install --id Gyan.FFmpeg -e
```

終わったら **PowerShell をいったん閉じて開き直して**ください（インストールしたコマンドが使えるようになります）。

- `uv`: Python と依存ライブラリを管理するツール。Python 本体も uv が自動で用意します。
- `ffmpeg`: M4A（AAC）などを読むのに使います。

## 3. mu-mix のダウンロードとセットアップ

```powershell
git clone https://github.com/YukiShima1010/mu-mix.git
```

```powershell
cd mu-mix
```

```powershell
uv sync
```

`uv sync` は初回だけ数分かかります。

## 4. アプリを起動する

```powershell
uv run mu-mix
```

曲をウィンドウにドラッグ＆ドロップすると分離が始まります。操作方法は Mac と同じです（[アプリの使い方](install-macos.md#4-アプリを起動する) の表を参照。⌘O は Ctrl+O）。

分離結果は `C:\Users\<ユーザー名>\Music\mu-mix\<曲名>\` に保存されます。

## 5. NVIDIA の GPU を使う（任意・開発者は未検証）

GPU を使うと分離が速くなります。NVIDIA の新しめのドライバーが必要です。

```powershell
uv pip install --reinstall torch --index-url https://download.pytorch.org/whl/cu130
```

そのあとは **`--no-sync` を付けて**起動します（付けないと CPU 版に戻ります）。

```powershell
uv run --no-sync mu-mix
```

GPU が使えているかは次のコマンドの「CUDA」の行で確認できます。

```powershell
uv run --no-sync mu-mix-diagnose --quick
```

## 6. うまくいかないとき

| 症状 | 対処 |
| --- | --- |
| `uv` や `git` が「認識されません」と出る | PowerShell を開き直してください |
| `この形式を読むには ffmpeg が必要です` | `winget install --id Gyan.FFmpeg -e` のあと PowerShell を開き直す |
| 起動時に `DLL load failed` や `c10.dll` のエラー | [Microsoft Visual C++ 再頒布可能パッケージ（x64）](https://aka.ms/vs/17/release/vc_redist.x64.exe) をインストール |
| `音声出力デバイスを開けません` | 設定 → システム → サウンド で出力先を確認 |
| 再生中に音が途切れる | 他の重いアプリを閉じてください。続く場合は下の診断結果を知らせてください |
| 分離がとても遅い | CPU での分離は時間がかかります。分離モードを「高速」にするか、5 章の GPU を試してください |

不具合を報告するときは、次のコマンドの出力を添えてください。

```powershell
uv run mu-mix-diagnose
```
