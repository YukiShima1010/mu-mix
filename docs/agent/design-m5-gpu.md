# 設計書: CPU / GPU の切り替え

| 項目 | 内容 |
| --- | --- |
| 対象要件 | S-04, S-10 |
| ステータス | 実装済み（2026-12-07。NVIDIA・Intel の実機は未確認） |

## できること・できないこと

アプリが切り替えられるのは、**入っている PyTorch が対応している GPU** だけ。
CPU 版の PyTorch しかない場合、GPU があってもアプリからは有効にできない（PyTorch の入れ替えが必要。配布版は入れ替え不可）。
そのため、GPU を使う配布版は、対応する PyTorch（Intel なら XPU 版）を入れてから作る。

## 使うデバイス

| 保存された選択 | Apple Silicon | CUDA / XPU が使える | GPU なし |
| --- | --- | --- | --- |
| なし（未回答） | MPS | CPU | CPU |
| GPU | MPS | CUDA / XPU | CPU |
| CPU | CPU | CPU | CPU |

選択は次に始める分離から反映する。実行中の分離は変えない。CLI は `--device` で指定する（保存された選択は使わない）。

## 画面

- 起動時、torch の読み込みに時間がかかるので別スレッドで GPU を調べる。
- CUDA / XPU が使えて未回答なら「対応した GPU が見つかりました。CPU から GPU に切り替えますか？」を一度だけ出す。
- 右下の［処理: CPU / GPU］のメニューで切り替える。
- Windows で NVIDIA / Intel Arc があるのに今の版で使えない場合は、メニューにそのことと手順書への案内を出す。
- 調べた結果は、ログに残す。

| ファイル | 役割 |
| --- | --- |
| `separation/demucs_engine.py` | GPU の検出（`available_gpu`）と、選択からデバイスを決める（`resolve_device`） |
| `gpu_hardware.py` | Windows の表示アダプター名（torch を使わない） |
| `prefs.py` | 選択の保存（`settings.json`、ログと同じフォルダ。`MU_MIX_PREFS` で差し替え） |
| `gui/main_window.py` | ボタン・メニュー・確認 |
