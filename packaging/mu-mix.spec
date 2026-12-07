# PyInstaller の設定。作る OS の上で実行する（他の OS 向けは作れない）。
#   uv run --with pyinstaller pyinstaller packaging/mu-mix.spec --noconfirm
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

root = Path(SPECPATH).parent
src = root / "src"
icons = root / "docs" / "icons"

sys.path.insert(0, str(src))
from mu_mix import __version__  # noqa: E402

# demucs はモデル一覧（remote/*.yaml）などのデータを実行時に読む
datas, binaries, hiddenimports = collect_all("demucs")
datas += [
    (str(src / "mu_mix" / "gui" / "assets"), "mu_mix/gui/assets"),
    (str(root / "LICENSE"), "."),
]

a = Analysis(
    [str(root / "packaging" / "launcher.py")],
    pathex=[str(src)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "matplotlib", "IPython", "pytest"],
)
pyz = PYZ(a.pure)

# 起動を速くするため、1 ファイルではなくフォルダ形式にする
exe = EXE(
    pyz,
    a.scripts,
    exclude_binaries=True,
    name="mu-mix",
    console=False,
    upx=False,
    icon=str(icons / ("mu-mix.icns" if sys.platform == "darwin" else "mu-mix.ico")),
)
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name="mu-mix")

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="mu-mix.app",
        icon=str(icons / "mu-mix.icns"),
        bundle_identifier="io.github.yukishima1010.mu-mix",
        version=__version__,
        info_plist={"NSHighResolutionCapable": True},
    )
