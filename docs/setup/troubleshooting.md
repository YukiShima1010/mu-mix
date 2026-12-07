# 困ったとき

[README に戻る](../../README.md) ｜ [使い方](usage.md)

## 起動できない

| 症状 | 対処 |
| --- | --- |
| Windows で「PC が保護されました」 | ［詳細情報］→［実行］ |
| Windows で `mu-mix.exe` を動かすと何も起きない・ファイルが無いと出る | zip を「すべて展開」してから、展開したフォルダの中の `mu-mix.exe` を開いてください |
| Windows で `DLL load failed` や `c10.dll` のエラー | [Microsoft Visual C++ 再頒布可能パッケージ（x64）](https://aka.ms/vs/17/release/vc_redist.x64.exe) をインストール |
| Mac で「開けません」「開発元を確認できません」 | システム設定 →「プライバシーとセキュリティ」→「このまま開く」 |
| Linux で `xcb` プラグインのエラー | `sudo apt install libxcb-cursor0` |

## 曲が開けない・分離できない

| 症状 | 対処 |
| --- | --- |
| `この形式を読むには ffmpeg が必要です` | macOS: `brew install ffmpeg` / Windows: `winget install --id Gyan.FFmpeg -e` / Linux: `sudo apt install ffmpeg`。入れたら mu-mix を起動し直してください |
| 初回の分離が始まらない・失敗する | AI モデルのダウンロードにインターネット接続が必要です |
| `曲が長すぎます` | 15 分以内の曲にしてください |
| 分離がとても遅い | 他のアプリを閉じるか、分離モードを「高速」にしてください。Windows / Linux の実行ファイル版は CPU で分離するため時間がかかります |
| `mps での分離に失敗したため CPU でやり直します` | Mac の GPU で動かない処理があり、CPU に切り替えています。結果は同じです |

## ディスクの空きが足りない

画面右下の［データ整理］で、分離した音声を削除できます。

## 音が出ない・途切れる

| 症状 | 対処 |
| --- | --- |
| `音声出力デバイスを開けません` | OS のサウンド設定で出力先を確認してください |
| Linux で `PortAudio が見つかりません` | `sudo apt install libportaudio2` |
| 再生中に音が途切れる | 他の重いアプリを閉じてください |

## 解決しないとき

画面右下の［ログ］→［コピー］で記録を取り、次の 2 つを添えて [Issue](https://github.com/YukiShima1010/mu-mix/issues) で知らせてください。

- 何をしたときに起きたか
- 画面のスクリーンショット

アプリが起動しないときは、次の場所のログファイルを見てください。

| OS | ログファイル |
| --- | --- |
| Windows | `%LOCALAPPDATA%\mu-mix\mu-mix.log` |
| macOS | `~/Library/Logs/mu-mix/mu-mix.log` |
| Linux | `~/.local/state/mu-mix/mu-mix.log` |

> ログには曲名が含まれるので、公開の場に貼る前に確認してください。
