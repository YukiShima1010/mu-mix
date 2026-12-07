# icons

mu-mix のアイコンとヘッダー画像です。著作権は YukiShima1010 が保有し、MIT ライセンスの対象外です（README の「ロゴ・ヘッダー画像の著作権」参照）。

| ファイル | 用途 |
| --- | --- |
| `mu-mix-icon.svg` | アイコンの原本（1024×1024） |
| `mu-mix-icon-{16,32,64,128,256,512,1024}.png` | 各サイズの PNG |
| `mu-mix.icns` | macOS アプリ用アイコン |
| `mu-mix.ico` | Windows 用アイコン（16〜256） |
| `mu-mix-banner.svg` | ヘッダー画像の原本（2240×1260） |
| `mu-mix-banner.png` / `mu-mix-banner-1120.png` | README 用ヘッダー（原寸 / 半分） |

アプリのウィンドウアイコンには `src/mu_mix/gui/assets/icon.png`（256px のコピー）を使っています。

PNG を作り直したら（SVG を変更したとき）、`uv run python scripts/make_icns.py` で `mu-mix.icns` も作り直します（`.ico` は別途）。

PNG の作り直し:

```bash
cd docs/icons
for s in 16 32 64 128 256 512 1024; do uvx --from cairosvg cairosvg mu-mix-icon.svg -o mu-mix-icon-$s.png --output-width $s --output-height $s; done
uvx --from cairosvg cairosvg mu-mix-banner.svg -o mu-mix-banner.png --output-width 2240 --output-height 1260
```
