# 実行ファイルの作り方（macOS / Windows / Linux）

配布版は PyInstaller で作り、GitHub Releases に添付する。設定は `packaging/mu-mix.spec`、起動口は `packaging/launcher.py`。

| OS | 確認状況 |
| --- | --- |
| Linux（aarch64） | 2026-12-08 に Raspberry Pi 5（Debian 13）で `0ecbf57` をビルドし、起動・M4A の読み込み・高速 / 高品質の分離まで確認（画面なし・音なし）。展開後 約 1.3 GB、tar.gz 約 394 MB。glibc 2.39 以上が必要 |
| Windows（x64） | 2026-12-08 にビルドと圧縮を確認（利用者の手元） |
| macOS / Linux（x86_64） | 未確認。作ったら下の「動作確認」を行い、この表を更新する |

## 共通の決まり

- **作る OS の上でビルドする。** 他の OS・CPU 向けは作れない（Apple Silicon と Intel の Mac も別）。
- 必要なもの: Git と uv。Python と依存ライブラリは uv が用意する。
- ffmpeg は同梱しない（ライセンスの都合）。M4A を開く利用者が自分で入れる。
- AI モデルは同梱しない。利用者の初回起動時にダウンロードされる。
- 1 ファイル形式ではなくフォルダ形式（起動が速い）。配るときは圧縮する。

### 版の番号

ビルド前に、次の 2 か所を同じ番号にして、`CHANGELOG.md` の `[Unreleased]` を版の見出しに移す。

- `src/mu_mix/__init__.py` の `__version__`
- `pyproject.toml` の `version`（変えたら `uv lock`）

以下の例の `0.1.0` は、その番号に置き換える。

### ビルド前の確認（全 OS）

```bash
git pull
```

```bash
uv sync --locked
```

```bash
uv run pytest -q
```

NVIDIA / Intel GPU 用の PyTorch を入れた環境では、`uv sync` で CPU 版に戻してから作る（GPU 版は 2 GB を超え、Releases に添付できないことがある）。

## Windows（x64）

Windows の PowerShell で、リポジトリのフォルダの中で実行する。

```powershell
uv run --with pyinstaller pyinstaller packaging/mu-mix.spec --noconfirm
```

出力は `dist\mu-mix\`（`mu-mix.exe` と `_internal`）。起動を確かめる。

```powershell
.\dist\mu-mix\mu-mix.exe
```

圧縮する。

```powershell
Compress-Archive -Path dist\mu-mix -DestinationPath mu-mix-0.1.0-windows-x64.zip -Force
```

- 署名していないので、利用者には SmartScreen の警告が出る（手順は [install-windows.md](../setup/install-windows.md)）。
- ウイルス対策ソフトが誤検知することがある。UPX は使わない設定にしてある。

## macOS（Apple Silicon）

ターミナルで、リポジトリのフォルダの中で実行する。

```bash
uv run --with pyinstaller pyinstaller packaging/mu-mix.spec --noconfirm
```

出力は `dist/mu-mix.app`（`dist/mu-mix/` は途中の成果物で、配らない）。起動を確かめる。

```bash
open dist/mu-mix.app
```

圧縮する。`zip` ではなく `ditto` を使う（シンボリックリンクと署名を保つ）。

```bash
ditto -c -k --sequesterRsrc --keepParent dist/mu-mix.app mu-mix-0.1.0-macos-arm64.zip
```

- PyInstaller が仮の署名（ad-hoc）を付ける。Apple の公証はしていないので、利用者は初回に「このまま開く」が必要（[install-macos.md](../setup/install-macos.md)）。
- Intel の Mac 向けは、Intel の Mac で同じ手順を実行し、ファイル名を `macos-x86_64` にする（PyTorch は 2.2 系になる。未確認）。

## Linux（x86_64 / aarch64）

ビルドするパソコンに、先に次を入れる。`libportaudio2` が無いと PortAudio が同梱されない（ビルドは成功し、`portaudio shared library not found` という警告だけが出る）。
なお、同梱しても Linux では OS 側の `libportaudio2` を探すので、**利用者にも `libportaudio2` を入れてもらう**（[install-linux.md](../setup/install-linux.md)）。

```bash
sudo apt install ffmpeg libportaudio2 libxcb-cursor0
```

```bash
uv run --with pyinstaller pyinstaller packaging/mu-mix.spec --noconfirm
```

出力は `dist/mu-mix/`。起動を確かめる。

```bash
./dist/mu-mix/mu-mix
```

圧縮する（ファイル名の末尾は CPU の種類になる）。

```bash
tar -C dist -czf mu-mix-0.1.0-linux-$(uname -m).tar.gz mu-mix
```

- 作ったパソコンより古いディストリビューションでは動かないことがある（glibc の版）。対応したい中で一番古い環境で作る。
- Raspberry Pi で作ると aarch64 版になる。x86_64 版は x86_64 の Linux で作る。

## 動作確認（添付する前に）

ビルドしたパソコンとは別の（Python を入れていない）パソコンが理想。

- [ ] 起動してスタート画面が出る。アイコンと日本語が崩れない
- [ ] 曲を開いて分離できる（初回はモデルのダウンロード）
- [ ] 再生して音が出る。プリセット・速度・ループが効く
- [ ] M4A を開ける（ffmpeg を入れた状態で。macOS は Finder から起動して確かめる）
- [ ] 書き出しできる（WAV / MP3）
- [ ] ［ログ］にエラーが無い

ログの場所: Windows `%LOCALAPPDATA%\mu-mix\mu-mix.log` / macOS `~/Library/Logs/mu-mix/mu-mix.log` / Linux `~/.local/state/mu-mix/mu-mix.log`

## GitHub Releases に添付する

GitHub の［Releases］→［Draft a new release］で、タグ `v0.1.0` を作り、圧縮したファイルを添付する。
利用者向けの手順は次のファイル名を前提にしているので、変えない。

| OS | ファイル名 |
| --- | --- |
| Windows | `mu-mix-<版>-windows-x64.zip` |
| macOS | `mu-mix-<版>-macos-arm64.zip` |
| Linux | `mu-mix-<版>-linux-x86_64.tar.gz` / `mu-mix-<版>-linux-aarch64.tar.gz` |

配布物には LGPL のライブラリ（PySide6 / Qt、libsndfile）が含まれる。フォルダ形式のまま配り（差し替えできる状態を保つ）、リリースの説明に README の「ライセンス」の一覧を載せる。
