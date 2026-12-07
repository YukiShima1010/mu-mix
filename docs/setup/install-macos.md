# インストール手順（macOS）

mu-mix を Mac にインストールして、曲をパートごとに分離するまでの手順です。

> **現在できること（M2）:** ターミナルのコマンドで、曲を 6 パートに分けて WAV で保存し、
> 再生しながらパートごとの音量・速度・ループを操作する。画面（GUI）は M3 で追加予定です。

## 1. 必要なもの

| もの | 確認・入手方法 |
| --- | --- |
| Apple Silicon の Mac（M1 以降）、メモリ 8 GB 以上 | Apple メニュー →「この Mac について」 |
| ディスク空き 3 GB 以上 | PyTorch 約 1 GB + AI モデル約 55 MB + 分離した音声 |
| Homebrew | <https://brew.sh/ja/> |
| Git | `xcode-select --install` で入る |

## 2. ツールのインストール

ターミナル（アプリケーション → ユーティリティ → ターミナル）で実行します。

```bash
brew install uv ffmpeg
```

- `uv`: Python と依存ライブラリを管理するツール。Python 本体も uv が自動で用意します。
- `ffmpeg`: M4A（AAC）などを読むのに使います。

## 3. mu-mix のダウンロードとセットアップ

```bash
git clone git@github.com:YukiShima1010/mu-mix.git
```

```bash
cd mu-mix
```

```bash
uv sync
```

`uv sync` は初回だけ数分かかります（PyTorch のダウンロード）。

> リポジトリは private です。クローンできない場合は、オーナーに GitHub アカウントを招待してもらってください。

## 4. 曲を分離する

```bash
uv run mu-mix-separate ~/Music/song.mp3
```

- 初回だけ AI モデル（約 55 MB）を HuggingFace からダウンロードします。
- 分離結果は `~/Music/mu-mix/<曲名>/fast/` に、パートごとの WAV ファイルとして保存されます。
- 同じ曲をもう一度実行すると、保存済みのファイルを再利用してすぐ終わります。

### よく使うオプション

| やりたいこと | コマンド |
| --- | --- |
| 高品質で分離する（時間は数倍） | `uv run mu-mix-separate song.mp3 --mode hq` |
| 保存先を変える | `uv run mu-mix-separate song.mp3 --out ~/Desktop/stems` |
| 分離し直す | `uv run mu-mix-separate song.mp3 --force` |
| GPU を使わず CPU で動かす | `uv run mu-mix-separate song.mp3 --device cpu` |
| 途中でやめる | `Ctrl + C` |

## 5. 再生しながら調整する（試聴）

```bash
uv run mu-mix-play ~/Music/mu-mix/song/fast
```

再生が始まったら、`mu-mix>` の後にコマンドを入力して Enter を押します。

| やりたいこと | 入力 |
| --- | --- |
| ベースを消す | `bass -inf` |
| ベースを戻す | `bass 0` |
| ドラムを大きく（+4 dB） | `drums +4` |
| ギターだけ聴く（ソロ切り替え） | `s guitar` |
| ボーカルをミュート切り替え | `m vocals` |
| 80% の速さにする（音程はそのまま） | `speed 80` |
| 30 秒〜45 秒を繰り返す | `loop 30 45` |
| 繰り返しをやめる | `loop off` |
| 60 秒の位置へ | `seek 60` |
| 再生 / 一時停止 | `p` |
| 今の設定を見る | `st` |
| 終了 | `q` |

パート名: `vocals`（ボーカル）`drums`（ドラム）`bass`（ベース）`guitar`（ギター）`piano`（ピアノ）`other`（その他）`master`（全体）

再生せずに、設定したバランスで WAV に書き出すこともできます。

```bash
uv run mu-mix-play ~/Music/mu-mix/song/fast --render ~/Desktop/no_bass.wav --gain bass=-inf --speed 0.8
```

## 6. うまくいかないとき

| 症状 | 対処 |
| --- | --- |
| `この形式を読むには ffmpeg が必要です` | `brew install ffmpeg` |
| `曲が長すぎます` | 15 分以内の曲にしてください |
| `mps での分離に失敗したため CPU でやり直します` と出る | GPU で動かない処理があったため CPU に切り替えました。時間はかかりますが結果は同じです。毎回出る場合は開発者に知らせてください |
| 動作が極端に遅い | 他のアプリを閉じてメモリを空けてください。`-v` を付けると詳細が出ます |
| `音声出力デバイスを開けません` | システム設定 → サウンド → 出力 で出力先を確認してください |
| 再生中に音が途切れる | 他の重いアプリを閉じてください。続く場合は `st` の「音切れ」回数を開発者に知らせてください |

## 7. 動作確認のお願い（開発者向けの報告）

次の結果を教えてもらえると、速度の調整に使えます。

```bash
time uv run mu-mix-separate ~/Music/song.mp3 --force
```

- 曲の長さ
- 表示された「デバイス」（`mps` なら GPU を使えています）
- 最後に出る `real` の時間

`mu-mix-play` で再生したときは、次も教えてください。

- 音が途切れないか（`st` で表示される「音切れ」の回数）
- `bass -inf` などの操作がすぐ音に反映されるか
- `speed 70`〜`speed 90` での音の自然さ（揺れ・にじみが気になるか）
- `loop` の継ぎ目でプツッと鳴らないか
