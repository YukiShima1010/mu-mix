# <img src="docs/icons/mu-mix-icon-128.png" width="40" align="top" alt="" /> mu-mix

<div align="center">

<img width="2240" height="1260" alt="mu-mix-header" src="docs/icons/mu-mix-banner.png" />

<p align="center">
  <img src="https://img.shields.io/badge/Python-3776AB.svg?logo=python&style=flat&logoColor=white">
  <img src="https://img.shields.io/badge/PyTorch-EE4C2C.svg?logo=pytorch&style=flat&logoColor=white">
  <img src="https://img.shields.io/badge/Qt%20(PySide6)-41CD52.svg?logo=qt&style=flat&logoColor=white">
  <img src="https://img.shields.io/badge/macOS-000000.svg?logo=apple&style=flat&logoColor=white">
  <img src="https://img.shields.io/badge/Windows-0078D4.svg?style=flat">
  <img src="https://img.shields.io/badge/Linux-FCC624.svg?logo=linux&style=flat&logoColor=black">
  <img src="https://img.shields.io/badge/License-MIT-yellow.svg?style=flat">
</p>

**好きなパートを、好きな音量で**

_AI で曲をパートごとに分けて、練習しやすい音に_

[ダウンロード](https://github.com/YukiShima1010/mu-mix/releases) • [はじめての方へ](#はじめての方へ) • [使い方](./docs/setup/usage.md) • [困ったとき](./docs/setup/troubleshooting.md) • [変更履歴](./CHANGELOG.md)

</div>

mu-mix（ミューミックス）は、手持ちの曲を AI で **ボーカル・ドラム・ベース・ギター・ピアノ・その他** の 6 パートに分け、
再生しながらパートごとの音量を自由に上げ下げできる macOS / Windows / Linux 向けのデスクトップアプリです。

「ベースだけ消して一緒に弾く」「ドラムを大きくして聴き取る」「難しいところをゆっくりループする」といった、楽器の練習や耳コピに向いています。
分離はすべて自分のパソコンの中で行い、曲をインターネットに送ることはありません。

### mu-mix の強み

| 強み | 内容 |
| --- | --- |
| **ダウンロードしてすぐ使える** | OS ごとの実行ファイルを展開して起動するだけ。Python などの準備は不要 |
| **曲を外に出さない** | 分離も再生もパソコンの中だけ。AI モデルを一度ダウンロードすれば、オフラインで使える |
| **6 パートに分けられる** | ボーカル・ドラム・ベースに加えて、ギター・ピアノも個別に調整できる |
| **待たずに練習を始められる** | 段階モードなら、速い方法で分けた音で始めて、裏でできた高品質版に自動で切り替わる |
| **用途を選ぶだけ** | プリセットで「カラオケ」「ベース」などを選べば、音量のバランスがすぐ整う |
| **練習の道具がそろっている** | 速度・キーの変更、A-B ループ、カウント、区間の保存、プレイリストまで 1 つのアプリで |
| **無料・オープンソース** | MIT ライセンス |

---

## はじめての方へ

上から順に進めれば使えるようになります。

| ステップ | やること | ページ |
| --- | --- | --- |
| **① ダウンロード** | 自分の OS の実行ファイルを入手する | **[Releases](https://github.com/YukiShima1010/mu-mix/releases)** |
| **② インストール** | 展開して起動する | 🍎 **[macOS](./docs/setup/install-macos.md)** ・ 🪟 **[Windows](./docs/setup/install-windows.md)** ・ 🐧 **[Linux](./docs/setup/install-linux.md)** |
| **③ 使い方** | 曲を開いて、音量を調整する | **[使い方](./docs/setup/usage.md)** |
| **④ 困ったとき** | 起動しない・音が出ないなど | **[困ったとき](./docs/setup/troubleshooting.md)** |

GPU（NVIDIA / Intel Arc）を使いたい、コマンドで使いたい場合は **[ソースコードで使用する](./docs/source/README.md)** を見てください。

---

## 画面

<div align="center">
<img width="1280" alt="mu-mix の画面（カラオケのプリセットを選んだ状態）" src="docs/images/screenshot.png" />
<br />
<sub>macOS での実際の画面（「カラオケ」のプリセットを選んで再生中）</sub>
</div>

---

## 機能

### 分ける

- **AI でパート分離** — Demucs（`htdemucs_6s`）で 6 パートに分け、パートごとに WAV ファイルとして保存
- **3 つの分離モード** — 段階（おすすめ：すぐ使い始めて、裏で高品質版に自動で切り替え）/ 高速 / 高品質
- **一度分けた曲はすぐ開く** — 分離結果を再利用するので、2 回目からは待ち時間なし
- **まとめて分離** — プレイリストの未分離の曲を、裏で 1 曲ずつ分離

### 調整する・練習する

- **モードプリセット** — 通常・カラオケ・ギター・ピアノ・ベース・ドラムをプルダウンで選ぶだけで、パートの音量をまとめて切り替え
- **ミキサー卓風の画面** — パートごとの縦フェーダー（-∞〜+12 dB）、左右（L / R）のレベルメーター、ミュート・ソロ、マスター音量
- **速度とキー** — 音程を変えずに速度を 50〜150%、キーを半音単位で ±6
- **区間の繰り返し** — 波形をドラッグするだけの A-B ループ、ループ前の間とカウント音、区間に名前を付けて保存
- **音割れ防止** — 音量を上げすぎても割れないリミッター付き

### まとめる・残す

- **プレイリスト** — 曲を並べて、前後の曲・リピート（1 曲 / 全曲）。最近開いた曲もすぐ開ける
- **書き出し** — 今の音量バランスで WAV / MP3 / FLAC に。速度・キーの反映、ループ区間だけの書き出しも可
- **設定の自動保存** — フェーダー・速度・ループを曲ごとに保存し、次に開いたとき元に戻す
- **保存データの整理** — たまった分離結果を、曲を選んで削除できる
- **ログ** — 分離にかかった時間やエラーをアプリ内で確認・コピー

Apple Silicon の Mac は GPU（MPS）で分離します。Windows の NVIDIA・Intel Arc の GPU は、[ソースコードから使う](./docs/source/windows.md)場合に追加設定で利用できます。

---

## 動作環境

| 必要なもの | 備考 |
| --- | --- |
| macOS（Apple Silicon）/ Windows 10・11（64bit）/ Linux（64bit） | Intel の Mac はソースコードから。Linux は実機での画面・音の確認がまだです |
| メモリ 8 GB 以上 | |
| ディスクの空き 3 GB 以上 | アプリ + AI モデル約 55 MB + 分離した音声 |
| 曲のファイル | WAV / MP3 / FLAC / M4A / AIFF、15 分まで（M4A は別途 ffmpeg が必要） |

> [!NOTE]
> 分離の精度はボーカル・ドラム・ベースが高く、**ギター・ピアノは他のパートが少し混ざります**。

---

## ドキュメント

### 使う人向け

- **[インストール（macOS）](./docs/setup/install-macos.md)** ・ **[（Windows）](./docs/setup/install-windows.md)** ・ **[（Linux）](./docs/setup/install-linux.md)**
- **[使い方](./docs/setup/usage.md)** - アプリの操作
- **[ソースコードで使用する](./docs/source/README.md)** - GPU の利用・コマンド
- **[困ったとき](./docs/setup/troubleshooting.md)** - 症状ごとの対処と不具合の報告方法
- **[変更履歴](./CHANGELOG.md)** - バージョンごとの変更点
- **[セキュリティポリシー](./SECURITY.md)** - 脆弱性の報告方法

### 開発する人向け

- **[ドキュメントの索引](./docs/README.md)** - 置き場所のルール
- **[実行ファイルの作り方](./docs/agent/build.md)** - macOS / Windows / Linux のビルドと配布
- **[要件定義書](./docs/agent/requirements.md)** - 機能・性能の要件（要件 ID 付き）
- **設計書** - [M1: 分離](./docs/agent/design-m1-separation.md) ・ [M2: ミキサー](./docs/agent/design-m2-mixer.md) ・ [M3: GUI](./docs/agent/design-m3-gui.md) ・ [M4: 段階モード・書き出し](./docs/agent/design-m4-stage-export-project.md) ・ [M6: 練習機能・プレイリスト](./docs/agent/design-m6-practice-playlist.md) ・ [M7: モードプリセット](./docs/agent/design-m7-presets.md)
- **[レビュー・動作確認の記録](./docs/review/)**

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
│  ├─ agent/                     # 要件定義書・設計書・ビルド手順
│  ├─ setup/                     # 実行ファイル版のインストール・使い方
│  ├─ source/                    # ソースコードから使う手順
│  ├─ review/                    # レビュー・動作確認の記録
│  ├─ archive/                   # 役目を終えた文書
│  ├─ images/                    # README 用の画面写真
│  └─ icons/                     # アイコン・ヘッダー画像
├─ packaging/                    # 実行ファイルを作る設定（PyInstaller）
├─ scripts/
│  ├─ screenshot.py              # 画面を画像に保存（開発用）
│  └─ make_icns.py               # macOS 用アイコンを作る（開発用）
├─ src/mu_mix/
│  ├─ cli.py                     # mu-mix-separate（分離 CLI）
│  ├─ play_cli.py                # mu-mix-play（試聴・書き出し CLI）
│  ├─ diagnose.py                # mu-mix-diagnose（環境診断）
│  ├─ pipeline.py                # 読み込み → 分離 → 保存
│  ├─ stems.py                   # 分離結果の保存と再利用
│  ├─ project.py                 # 曲ごとの設定の保存
│  ├─ presets.py                 # モードプリセット
│  ├─ cache.py                   # 分離結果の一覧と削除
│  ├─ prefs.py                   # アプリ全体の設定
│  ├─ applog.py                  # ログ
│  ├─ audio/                     # 読み書き・ミキサー・速度変更・ループ・リミッター・再生
│  ├─ separation/                # 分離エンジン（Demucs）
│  └─ gui/                       # 画面（フェーダー・波形・再生バー・プレイリスト・メイン画面）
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

---

## ライセンス

このプロジェクトは MIT ライセンスの下で公開されています。詳細は [LICENSE](./LICENSE) を参照してください。

主な依存ライブラリのライセンス: Demucs（MIT）、PyTorch（BSD-3-Clause）、NumPy（BSD-3-Clause）、soundfile（BSD-3-Clause）/ libsndfile（LGPL-2.1）、sounddevice / PortAudio（MIT）、PySide6（LGPL-3.0）、ffmpeg（LGPL / GPL、同梱せず、利用者がインストールして外部コマンドとして使用）

---

## コピーライト

`Copyright © 2026 YukiShima1010. All rights reserved.`
