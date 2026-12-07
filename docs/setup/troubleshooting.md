# 困ったとき

[README に戻る](../../README.md) ｜ [使い方](usage.md)

## 起動できない

| 症状 | 対処 |
| --- | --- |
| `Failed to spawn: mu-mix`（または `mu-mix-diagnose`）/ `No such file or directory` | **mu-mix のフォルダの外で実行しています。** `cd mu-mix` してから実行してください。フォルダの中でも出る場合は `git pull` のあと `uv sync` |
| `uv` や `git` が見つからない・認識されない | ターミナル（PowerShell）を開き直してください |
| Windows で `DLL load failed` や `c10.dll` のエラー | [Microsoft Visual C++ 再頒布可能パッケージ（x64）](https://aka.ms/vs/17/release/vc_redist.x64.exe) をインストール |
| Linux で `xcb` プラグインのエラー | `sudo apt install libxcb-cursor0` |

## 曲が開けない・分離できない

| 症状 | 対処 |
| --- | --- |
| `この形式を読むには ffmpeg が必要です` | macOS: `brew install ffmpeg` / Windows: `winget install --id Gyan.FFmpeg -e` / Linux: `sudo apt install ffmpeg` |
| `曲が長すぎます` | 15 分以内の曲にしてください |
| 分離がとても遅い | 他のアプリを閉じるか、分離モードを「高速」にしてください。Windows / Linux は CPU で分離するため時間がかかります |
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

アプリが開くときは、画面右下の［ログ］→［コピー］で記録を取れます。ログには曲名が含まれるので、公開の場に貼る前に確認してください。

**mu-mix のフォルダに移動してから**、診断コマンドを実行します（5 分ほどかかります）。

```bash
cd mu-mix
```

```bash
uv run mu-mix-diagnose
```

表示された結果と、次の 2 つを添えて [Issue](https://github.com/YukiShima1010/mu-mix/issues) で知らせてください。

- 何をしたときに起きたか
- 画面のスクリーンショットや、ターミナルに出たエラー

> 診断結果に曲名やユーザー名は含まれません。ターミナルの画面をそのまま貼ると、ユーザー名やパソコン名が写ることがあるので注意してください。
