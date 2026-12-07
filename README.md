# <img src="docs/icons/mu-mix-icon-128.png" width="40" align="top" alt="" /> mu-mix

<div align="center">

<img width="2240" height="1260" alt="mu-mix-header" src="docs/icons/mu-mix-banner.png" />

<p align="center">
  <img src="https://img.shields.io/badge/Python-3776AB.svg?logo=python&style=flat&logoColor=white">
  <img src="https://img.shields.io/badge/PyTorch-EE4C2C.svg?logo=pytorch&style=flat&logoColor=white">
  <img src="https://img.shields.io/badge/Qt%20(PySide6)-41CD52.svg?logo=qt&style=flat&logoColor=white">
  <img src="https://img.shields.io/badge/macOS-000000.svg?logo=apple&style=flat&logoColor=white">
  <img src="https://img.shields.io/badge/Windows-0078D4.svg?style=flat">
  <img src="https://img.shields.io/badge/License-MIT-yellow.svg?style=flat">
</p>

**好きなパートを、好きな音量で**

_AI で曲をパートごとに分けて、練習しやすい音に_

[macOS ガイド](./docs/setup/install-macos.md) • [Windows ガイド](./docs/setup/install-windows.md) • [使い方](./docs/setup/install-macos.md#4-アプリを起動する) • [要件定義書](./docs/agent/requirements.md) • [変更履歴](./CHANGELOG.md)

</div>

mu-mix（ミューミックス）は、手持ちの曲を AI で **ボーカル・ドラム・ベース・ギター・ピアノ・その他** の 6 パートに分け、
再生しながらパートごとの音量を自由に上げ下げできる macOS / Windows 向けのデスクトップアプリです。

「ベースだけ消して一緒に弾く」「ドラムを大きくして聴き取る」「難しいところをゆっくりループする」といった、楽器の練習や耳コピに向いています。
分離はすべて自分のパソコンの中で行い、曲をインターネットに送ることはありません。

---

## 画面

<div align="center">
<img width="1280" alt="Mac で mu-mix を使っている画面" src="docs/images/screenshot-mac.png" />
<br />
<sub>macOS での実際の画面（段階モードで、裏で高品質版を作成中）</sub>
</div>

---

## 機能

- **AI でパート分離** — Demucs（`htdemucs_6s`）で 6 パートに分け、パートごとに WAV ファイルとして保存
- **3 つの分離モード** — 段階（おすすめ：すぐ使い始めて、裏で高品質版に自動で切り替え）/ 高速 / 高品質
- **ミキサー卓風の画面** — パートごとの縦フェーダー（-∞〜+12 dB）、レベルメーター、ミュート・ソロ、マスター音量
- **練習向けの再生** — 音程を変えずに速度を 50〜150% に変更、波形をドラッグするだけの A-B ループ
- **音割れ防止** — 音量を上げすぎても割れないリミッター付き
- **書き出し** — 今の音量バランスで WAV / MP3 / FLAC に。速度の反映・ループ区間だけの書き出しも可
- **設定の自動保存** — フェーダー・速度・ループを曲ごとに保存し、次に開いたとき元に戻す
- **一度分けた曲はすぐ開く** — 分離結果を再利用するので、2 回目からは待ち時間なし
- **GPU を活用** — Apple Silicon の GPU（MPS）で高速に分離。使えないときは自動で CPU に切り替え（Windows の NVIDIA GPU は追加設定で利用可）
- **コマンドでも使える** — 分離・試聴・書き出し・環境診断の CLI 付き

---

## セットアップ

詳しい手順とトラブルシューティングは、お使いの OS のガイドを見てください。

| OS | ガイド |
| --- | --- |
| 🍎 macOS | **[セットアップガイド（macOS）](./docs/setup/install-macos.md)** |
| 🪟 Windows | **[セットアップガイド（Windows）](./docs/setup/install-windows.md)** |

### 1. 必要なもの

| 必要なもの | 備考 |
| --- | --- |
| macOS または Windows 10 / 11（64bit） | Mac は Apple Silicon 推奨。Windows は NVIDIA GPU が無くても CPU で動きます |
| メモリ 8 GB 以上 | |
| ディスクの空き 3 GB 以上 | PyTorch 約 1 GB + AI モデル約 55 MB + 分離した音声 |
| 曲のファイル | WAV / MP3 / FLAC / M4A / AIFF、15 分まで |

### 2. クイックスタート

**macOS**（[Homebrew](https://brew.sh/ja/) が必要）

```bash
brew install uv ffmpeg
git clone https://github.com/YukiShima1010/mu-mix.git
cd mu-mix
uv sync
uv run mu-mix
```

**Windows**（PowerShell）

```powershell
winget install --id astral-sh.uv -e
winget install --id Git.Git -e
winget install --id Gyan.FFmpeg -e
# ここで PowerShell を開き直す
git clone https://github.com/YukiShima1010/mu-mix.git
cd mu-mix
uv sync
uv run mu-mix
```

起動したら、曲をウィンドウにドラッグ＆ドロップするだけで分離が始まります。初回だけ AI モデルをダウンロードします。

| やりたいこと | 操作 |
| --- | --- |
| 再生 / 一時停止 | Space キー |
| パートの音量を変える | フェーダーをドラッグ（ダブルクリックで 0 dB） |
| パートを消す / それだけ聴く | M（ミュート）/ S（ソロ） |
| 区間を繰り返す | 波形の上を左右にドラッグ |
| ゆっくり再生 | 右上の「速度」スライダー |
| ファイルにする | ［書き出し…］ |

> [!TIP]
> うまく動かないときは `uv run mu-mix-diagnose` を実行すると、環境・GPU・音声デバイス・分離速度をまとめて確認できます。

> [!NOTE]
> - 分離の精度はボーカル・ドラム・ベースが高く、**ギター・ピアノは他のパートが少し混ざります**。
> - 分離した音には、わずかなノイズや「にじみ」が残ることがあります。

---

## ドキュメント

- **[セットアップガイド（macOS）](./docs/setup/install-macos.md)** - インストール手順、アプリと CLI の使い方、トラブルシューティング
- **[セットアップガイド（Windows）](./docs/setup/install-windows.md)** - Windows のインストール手順とトラブルシューティング
- **[要件定義書](./docs/agent/requirements.md)** - 機能・性能の要件（要件 ID 付き）
- **設計書** - 開発者向けの詳しい設計
  - [M1: 音源分離 CLI とステム保存](./docs/agent/design-m1-separation.md)
  - [M2: リアルタイムミキサー（速度変更・A-B ループ）](./docs/agent/design-m2-mixer.md)
  - [M3: GUI（ミキサー卓風の画面）](./docs/agent/design-m3-gui.md)
  - [M4: 段階モード・書き出し・設定の保存](./docs/agent/design-m4-stage-export-project.md)
- **[動作確認チェックリスト](./docs/review/2026-12-07-m5-mac-checklist.md)** - Mac での確認項目
- **[変更履歴](./CHANGELOG.md)** - バージョンごとの変更点
- **[セキュリティポリシー](./SECURITY.md)** - 脆弱性の報告方法

---

## プロジェクト構成

```
mu-mix/
├─ .claude/
│  └─ settings.json              # Claude Code の権限設定
├─ .github/workflows/test.yml    # Ubuntu / Windows / macOS の自動テスト
├─ .gitignore                    # Git 管理から除外するファイル（音声・モデルなど）
├─ .python-version               # 開発用の Python バージョン
├─ CHANGELOG.md                  # 変更履歴
├─ CLAUDE.md                     # Claude Code 向けの開発ガイド
├─ LICENSE                       # MIT ライセンス
├─ README.md                     # このファイル
├─ SECURITY.md                   # 脆弱性報告に関する案内
├─ pyproject.toml                # パッケージ情報・依存関係・コマンド定義
├─ uv.lock                       # 依存関係のロックファイル
├─ docs/
│  ├─ README.md                  # ドキュメントの索引と置き場所のルール
│  ├─ agent/                     # 要件定義書・設計書・画面画像
│  ├─ setup/                     # インストール・使い方
│  ├─ review/                    # レビュー・動作確認の記録
│  ├─ archive/                   # 役目を終えた文書
│  ├─ images/                    # README 用の画面写真
│  └─ icons/                     # アイコン・ヘッダー画像
├─ scripts/
│  └─ screenshot.py              # 画面を画像に保存（開発用）
├─ src/mu_mix/
│  ├─ cli.py                     # mu-mix-separate（分離 CLI）
│  ├─ play_cli.py                # mu-mix-play（試聴・書き出し CLI）
│  ├─ diagnose.py                # mu-mix-diagnose（環境診断）
│  ├─ pipeline.py                # 読み込み → 分離 → 保存
│  ├─ stems.py                   # 分離結果の保存と再利用
│  ├─ project.py                 # 曲ごとの設定の保存
│  ├─ audio/                     # 読み書き・ミキサー・速度変更・ループ・リミッター・再生
│  ├─ separation/                # 分離エンジン（Demucs）
│  └─ gui/                       # 画面（フェーダー・波形・再生バー・メイン画面）
└─ tests/                        # pytest のテスト（GUI は pytest-qt）
```

---

## 技術スタック

### コア技術

| カテゴリ | 技術 | バージョン |
| --- | --- | --- |
| **言語** | Python | `>=3.11, <3.14`（開発: `3.12`） |
| **音源分離** | Demucs（`htdemucs_6s`） | `>=4.1` |
| **機械学習** | PyTorch | `>=2.5`（Apple Silicon は MPS で GPU 計算） |
| **GUI** | PySide6-Essentials（Qt for Python） | `>=6.8` |
| **パッケージマネージャー** | uv | — |

### 音声処理

| 用途 | ライブラリ / 方式 | バージョン |
| --- | --- | --- |
| **数値計算** | NumPy | `>=1.26` |
| **音声ファイルの読み書き** | soundfile（libsndfile） | `>=0.12` |
| **再生** | sounddevice（PortAudio） | `>=0.5` |
| **速度変更（音程維持）** | 自作のストリーミング WSOLA | — |
| **M4A などの変換** | ffmpeg（外部コマンド） | — |

### 開発ツール

| 用途 | ツール | バージョン |
| --- | --- | --- |
| **テスト** | pytest | `>=8` |
| **GUI テスト** | pytest-qt | `>=4.4` |
| **静的解析・整形** | ruff | `>=0.6` |

---

## ロゴ・ヘッダー画像の著作権

本プロジェクトで使用しているロゴおよびヘッダー画像の著作権は、制作者である**YukiShima1010**が保有しています。これらの画像は、MIT ライセンスの対象となるソースコードには含まれません。無断転載、改変、再配布、商用利用を禁止します。

---

## 免責事項

このプロジェクトは、手持ちの音楽をパートごとに分けて、楽器の練習や耳コピに役立てるためのツールです。分離した音声や書き出したファイルは、著作権法で認められた私的利用の範囲でお使いください。分離した音源の再配布・公開はしないでください。mu-mix の使用によって生じた損害について、作者は一切責任を負いません。

---

## 開発者

**YukiShima1010**

- GitHub: [@YukiShima1010](https://github.com/YukiShima1010)
- Repository: [mu-mix](https://github.com/YukiShima1010/mu-mix)

<div align="center">

**Let's Enjoy Music!** 🌟

_好きなパートを、好きな音量で_

</div>

---

## ライセンス

このプロジェクトは MIT ライセンスの下で公開されています。詳細は [LICENSE](./LICENSE) を参照してください。

主な依存ライブラリのライセンス: Demucs（MIT）、PyTorch（BSD-3-Clause）、NumPy（BSD-3-Clause）、soundfile（BSD-3-Clause）/ libsndfile（LGPL-2.1）、sounddevice / PortAudio（MIT）、PySide6（LGPL-3.0）、ffmpeg（LGPL / GPL、別途インストールして外部コマンドとして使用）

---

## コピーライト

`Copyright © 2026 YukiShima1010. All rights reserved.`
