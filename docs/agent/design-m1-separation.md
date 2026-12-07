# M1 設計書: 音源分離 CLI とステム保存

| 項目 | 内容 |
| --- | --- |
| 対象マイルストーン | M1 |
| 対象要件 | F-01（CLI 版）, F-03, F-05, S-01〜S-04, S-07（中断のみ）, S-08, S-09, E-01〜E-03 |
| ステータス | 実装済み（2026-12-07） |
| 関連 | [requirements.md](requirements.md) |

## 1. ゴール

GUI より先に、**コマンド 1 つで曲を 6 パートに分けて WAV に保存できる**状態にする。
ここで作る部品（読み込み・分離エンジン・ステム保存）は、M3 以降の GUI からそのまま使う。

```bash
uv run mu-mix-separate song.mp3              # 高速モード
uv run mu-mix-separate song.mp3 --mode hq    # 高品質モード
```

## 2. モジュール構成と依存の向き

```
cli.py ──▶ pipeline.py ──▶ audio/io.py          （読み込み・WAV 保存）
                │
                ├──────▶ stems.py              （保存先の決定・manifest・再利用判定）
                │
                └──────▶ separation/base.py    （Separator インターフェース・モード定義）
                                 ▲
                 separation/demucs_engine.py   （Demucs 実装。torch を import するのはここだけ）
```

- GUI・CLI は `pipeline.separate_file()` と `separation.base` の型だけを使う。
- `demucs_engine` は import に数秒かかる（torch）。CLI では引数チェックの後に遅延 import する。
- 分離エンジンを差し替えるときは `Separator` プロトコルを満たすクラスを作るだけでよい（N-05）。

| ファイル | 役割 |
| --- | --- |
| `src/mu_mix/audio/io.py` | 読み込み（soundfile、ダメなら ffmpeg）、長さチェック、24bit WAV 保存 |
| `src/mu_mix/separation/base.py` | パート名・日本語ラベル、`SeparationMode`、モードごとのパラメータ、`Separator` プロトコル |
| `src/mu_mix/separation/demucs_engine.py` | `DemucsSeparator`。デバイス選択、正規化、進捗変換、MPS 失敗時の CPU やり直し |
| `src/mu_mix/stems.py` | 保存先パス、`manifest.json`、再利用判定 |
| `src/mu_mix/pipeline.py` | 読み込み → 分離 → 保存をつなぐ共通入口 |
| `src/mu_mix/cli.py` | `mu-mix-separate` コマンド |

## 3. 音声の内部表現

- `numpy.ndarray`、`float32`、形は `(チャンネル数, サンプル数)`。
- 読み込みは元のサンプルレート・チャンネル数のまま。44.1 kHz ステレオへの変換は分離エンジン側（`demucs.audio.convert_audio`）で行う。
- 分離後のステムは **44.1 kHz ステレオ**（モデルの出力）。
- 保存は 24bit PCM の WAV。±1.0 を超える値はクリップする。

## 4. ファイル読み込み（F-03, F-05）

1. 拡張子チェック（`.wav .mp3 .flac .m4a .aac .aiff .aif`）。
2. `soundfile.info()` で長さを調べる。読めなければ `ffprobe` で調べる。
3. 15 分を超えたら `AudioLoadError`（日本語メッセージ）。全体を読む前に弾く。
4. `soundfile.read()` で読む。読めなければ `ffmpeg` で `f32le` にデコードして読む（M4A/AAC）。
5. ffmpeg が無い場合は「`brew install ffmpeg` してください」というエラーにする。

`AudioLoadError` のメッセージは GUI でもそのまま表示する前提で日本語にしている。

## 5. 分離エンジン（S-01〜S-04, S-09）

### 5.1 モデル

- `demucs` 4.1 系（2026-07 リリース、MIT）。モデルは `htdemucs_6s`。
- モデルの重みは初回のみ **HuggingFace Hub（`adefossez/HTDemucs-6s`）**からダウンロードされ、`~/.cache/huggingface/` にキャッシュされる。約 50 MB。
- `HF_HUB_DISABLE_TELEMETRY=1` を設定し、ダウンロード以外の通信をしない（N-07）。

### 5.2 デバイス選択（S-04）

| `--device` | 動き |
| --- | --- |
| `auto`（既定） | MPS（Apple Silicon の GPU）→ CUDA → CPU の順に使えるものを選ぶ |
| `mps` / `cuda` / `cpu` | 指定どおり |

- torch を import する前に `PYTORCH_ENABLE_MPS_FALLBACK=1` を設定し、MPS が対応していない演算だけ CPU で実行させる。
- それでも MPS で `RuntimeError` / `NotImplementedError` が出た場合は、進捗を 0 に戻して **CPU で最初からやり直す**。`SeparationResult.device` に実際に使ったデバイスを記録する。

### 5.3 処理の流れ

```
float32 配列 ──▶ convert_audio（44.1kHz・ステレオ化）
            ──▶ 正規化 (x - mean) / std        ※ demucs.api と同じ
            ──▶ apply_model(split=True, shifts, overlap)   ※ 区間ごとに計算
            ──▶ 逆正規化 ──▶ パート名 → 配列 の dict
```

- `split=True` で曲を約 7.8 秒の区間に分けて計算する。曲全体のテンソルは CPU メモリに置き、計算だけをデバイスで行う（S-09）。
- メモリ目安（15 分・ステレオ・float32）: 入力 約 0.3 GB + 出力 6 パート 約 1.9 GB。8 GB の Mac で収まる。

### 5.4 分離モード（S-03）

| モード | `shifts` | `overlap` | 備考 |
| --- | --- | --- | --- |
| `fast`（高速） | 1 | 0.1 | |
| `hq`（高品質） | 4 | 0.25 | 少しずらして 4 回分離し平均する。時間は約 4 倍以上 |

値は `separation/base.py` の `MODE_PARAMS` に集約している。M5 で M1 Mac の実測により調整する。
「段階」モードは fast → hq を順に実行するジョブ管理として M4 で作る（エンジン側の変更は不要）。

### 5.5 進捗とキャンセル（S-05, S-07）

- Demucs の `callback` は区間ごとに `state=start/end` で呼ばれる。`_Progress` が次の式で 0.0〜1.0 に変換する。

  `進捗 = (完了したパス数 + 現在のパス内の位置) / (モデル数 × shifts)`

  - 現在のパス内の位置 = `segment_offset / audio_length`
  - 逆戻りしないよう単調増加にし、分離が完全に終わるまでは 0.99 で止める。終わったら 1.0。
- キャンセルは `threading.Event`。セットされているとコールバック内で `KeyboardInterrupt` を送出し（Demucs の中断の仕様）、`SeparationCancelled` に変換する。
- 区間の境目でしか止まらないので、キャンセルの反映には最大で 1 区間分（数秒）かかる。

## 6. ステムの保存と再利用（E-01〜E-03, S-08）

### 6.1 保存先

```
~/Music/mu-mix/                ← --out で変更可（E-02）
└── <曲名>/          # 同じ名前の別の曲は <曲名> (2)/（stems.song_dir）
    ├── fast/
    │   ├── <曲名>_vocals.wav
    │   ├── <曲名>_drums.wav
    │   ├── <曲名>_bass.wav
    │   ├── <曲名>_guitar.wav
    │   ├── <曲名>_piano.wav
    │   ├── <曲名>_other.wav
    │   └── manifest.json
    └── hq/
        └── （同じ構成）
```

- 曲名は元ファイル名（拡張子なし）。`/ \ : * ? " < > |` と制御文字は `_` に置き換える。日本語はそのまま。

### 6.2 manifest.json

```json
{
  "version": 1,
  "source": { "path": "/Users/.../song.mp3", "size": 8123456, "mtime_ns": 1765000000000000000 },
  "mode": "fast",
  "model": "htdemucs_6s",
  "samplerate": 44100,
  "device": "mps",
  "stems": { "vocals": "song_vocals.wav", "...": "..." }
}
```

- 6 本の WAV を書き終えてから **最後に** manifest を書く。途中で落ちた場合は manifest が無いので再利用されない。

### 6.3 再利用の条件（S-08）

次をすべて満たすときだけ分離をスキップする。`--force` で常に分離し直す。

1. manifest が読めて、`version` と `mode` が一致する
2. 元ファイルのパス・サイズ・更新時刻が一致する
3. 6 パートすべての WAV が存在する

**既知の制限:** 別フォルダにある同名の曲（例: `A/song.mp3` と `B/song.mp3`）は同じ保存先になる。後から分離したほうで上書きされる（manifest の元ファイル情報が違うので、取り違えて再利用することはない）。必要になったら保存先にハッシュを付ける。

## 7. CLI（`mu-mix-separate`）

| 引数 | 既定 | 説明 |
| --- | --- | --- |
| `input` | — | 音声ファイル |
| `--mode {fast,hq}` | `fast` | 分離モード |
| `--out DIR` | `~/Music/mu-mix` | 保存先 |
| `--device {auto,mps,cuda,cpu}` | `auto` | 計算デバイス |
| `--force` | — | 保存済みでも分離し直す |
| `-v` | — | 詳細ログ |

| 終了コード | 意味 |
| --- | --- |
| 0 | 成功（再利用を含む） |
| 2 | 引数エラー・読み込みエラー |
| 130 | Ctrl+C で中断 |

進捗は標準エラーに `分離中 ████░░ 42.0%  経過 0:31  残り約 0:13` の形で 1 行を書き換えて表示する。

## 8. テスト

| ファイル | 内容 | 実行 |
| --- | --- | --- |
| `tests/test_audio_io.py` | 読み書き往復、クリップ、モノラル、長さ上限、壊れたファイル、M4A（ffmpeg） | 通常 |
| `tests/test_stems.py` | 保存先・ファイル名、manifest、再利用・強制・元ファイル変更・欠損時 | 通常 |
| `tests/test_progress.py` | 進捗の単調増加・shifts 換算・キャンセル | 通常 |
| `tests/test_cli.py` | ヘルプ、引数エラー、偽エンジンでの一連の流れ、読み込みエラー | 通常 |
| `tests/test_demucs_slow.py` | 実モデルで合成音（ベース + キック）を分離し、ベース・ドラムに音が集まるか。モノラル 48 kHz 入力 | `-m slow` |

テストでは `tests/conftest.py` の `FakeSeparator`（入力を 6 等分して返す）を使い、AI モデルなしで流れを確認する。

## 9. 開発機での実測（参考）

Raspberry Pi 5（CPU のみ・8 GB）で 10 秒の合成音を高速モード: **約 31 秒**（モデル読み込み込み約 38 秒）。
分離結果の RMS: ベース 0.126 / ドラム 0.046 / その他 4 パート 約 0.010。

M1 Mac（MPS）での時間は未計測。M5 の動作確認で計測し、要件 N-01 を満たすか確認する。

## 10. M2 以降への引き継ぎ

- GUI からは `pipeline.separate_file()` を QThread 上で呼び、`progress` を Qt シグナルにつなぐ。`cancel` は `threading.Event`。
- 段階モード（M4）は `separate_file(mode=FAST)` → `separate_file(mode=HQ)` を順に実行し、HQ 完了時にミキサーのステムを差し替える。
- ミキサー（M2）は `StemSet.paths` の 6 本の WAV を読み込んで使う。
