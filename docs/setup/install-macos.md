# インストール（macOS）

[README に戻る](../../README.md) ｜ 他の OS: [Windows](install-windows.md) ・ [Linux](install-linux.md)

## 必要なもの

| もの | 備考 |
| --- | --- |
| Apple Silicon（M1 以降）の Mac | Intel の Mac は[ソースコードから使う](../source/macos.md) |
| メモリ 8 GB 以上 | |
| ディスクの空き 3 GB 以上 | アプリ・AI モデル・分離した音声 |

Python などを別に入れる必要はありません。

## インストール

1. [Releases](https://github.com/YukiShima1010/mu-mix/releases) から、`mu-mix-（版）-macos-arm64.zip` をダウンロードします。
2. zip をダブルクリックして展開します。
3. できた **`mu-mix.app`** を「アプリケーション」フォルダに移します。

## 起動する

`mu-mix.app` をダブルクリックします。

- 初回は「開けません」「開発元を確認できません」と表示されます（Apple の公証を受けていないためです）。一度閉じて、**システム設定 →「プライバシーとセキュリティ」→ 下のほうの「このまま開く」** を押します。
- 最初に曲を開いたときだけ、AI モデル（約 55 MB）をダウンロードします。

画面が開いたらインストール完了です。次は **[使い方](usage.md)** へ。
うまくいかないときは **[困ったとき](troubleshooting.md)** を見てください。

## M4A の曲を開く（任意）

M4A / AAC を開くには ffmpeg が必要です（WAV / MP3 / FLAC / AIFF は不要）。[Homebrew](https://brew.sh/ja/) を入れて、「ターミナル」で次を実行します。

```bash
brew install ffmpeg
```

## 新しい版にする

新しい zip を展開して、「アプリケーション」の `mu-mix.app` を置き換えます。分離した音声と設定は残ります。
