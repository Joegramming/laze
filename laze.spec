# Build the page first (npm --prefix web run build), then: .venv\Scripts\python -m PyInstaller --noconfirm laze.spec
# Result: dist/Laze/Laze.exe, which needs no Python or Node.js.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

sys.path[:0] = [SPECPATH, str(Path(SPECPATH, "scripts"))]
from agent.tray import moon
from licenses import collect

icon = Path(workpath, "laze.ico")
moon().save(icon)

a = Analysis(
    ["agent/main.py"],
    pathex=["."],
    datas=[("web/dist", "web/dist")],
    hiddenimports=collect_submodules("winrt"),  # the winrt packages load each other from C code
    excludes=["setuptools"],  # build tools that Laze never uses
)
bundled = [source for toc in (a.pure, a.binaries, a.datas, a.scripts) for _, source, _ in toc if source]
licenses = [(str(Path(folder, Path(file).name)), file, "DATA") for file, folder in collect(bundled)]

pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="Laze", icon=str(icon), console=False, upx=False)
COLLECT(exe, a.binaries, a.datas, licenses, name="Laze", upx=False)
