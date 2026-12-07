# ソースコードから使う

[README に戻る](../../README.md)

ふつうに使うだけなら、[実行ファイル版](../../README.md#はじめての方へ)が簡単です。
次の場合は、ソースコードから使います。

- NVIDIA・Intel Arc の GPU で分離したい（Windows）
- Intel の Mac で使う
- コマンドで分離・書き出しをしたい、開発に参加したい

## OS を選ぶ

- 🪟 **[Windows](windows.md)**
- 🍎 **[macOS](macos.md)**
- 🐧 **[Linux](linux.md)**

## 新しい版にする

mu-mix のフォルダで実行します。

```bash
git pull
```

```bash
uv sync
```

## コマンドで使う

アプリを使わず、ターミナルから操作することもできます（実行ファイル版には含まれません）。

| やりたいこと | コマンド |
| --- | --- |
| 分離する | `uv run mu-mix-separate song.mp3` |
| 高品質で分離する | `uv run mu-mix-separate song.mp3 --mode hq` |
| 保存先を変える | `uv run mu-mix-separate song.mp3 --out フォルダ` |
| 分離し直す | `uv run mu-mix-separate song.mp3 --force` |
| CPU で分離する | `uv run mu-mix-separate song.mp3 --device cpu` |
| 再生しながら操作する | `uv run mu-mix-play 分離結果のフォルダ`（起動後に `h` でコマンド一覧） |
| ベースを消して書き出す | `uv run mu-mix-play 分離結果のフォルダ --render out.wav --gain bass=-inf` |

## 困ったとき

アプリの中の症状は、[困ったとき](../setup/troubleshooting.md)も見てください。

| 症状 | 対処 |
| --- | --- |
| `Failed to spawn: mu-mix`（または `mu-mix-diagnose`）/ `No such file or directory` | **mu-mix のフォルダの外で実行しています。** `cd mu-mix` してから実行してください。フォルダの中でも出る場合は `git pull` のあと `uv sync` |
| `uv` や `git` が見つからない・認識されない | ターミナル（PowerShell）を開き直してください |

環境と速さを調べる診断コマンドもあります（5 分ほど）。結果に曲名やユーザー名は含まれません。

```bash
uv run mu-mix-diagnose
```
