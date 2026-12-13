# PyInstaller build for the API the desktop app runs. Built by build.py.
# -*- mode: python -*-

from importlib.util import find_spec
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

here = Path(SPECPATH)
backend = here.parent / "backend"


def not_tests(module):
    # Test helpers import pytest plugins the app doesn't ship.
    return ".tests" not in module and ".testing" not in module


datas, binaries, hidden = [], [], []
# These load data files or native libraries at runtime that PyInstaller can't find on its own.
for package in ("scipy", "xgboost", "lightgbm", "shap", "sklearn", "statsmodels", "reportlab", "uvicorn", "apscheduler"):
    if find_spec(package) is None:  # older versions don't use every package
        continue
    d, b, h = collect_all(package, filter_submodules=not_tests)
    datas += d
    binaries += b
    hidden += h
hidden += collect_submodules("app")

# Versions before 0.3.0 create these folders next to the code when they start,
# so they must exist in the read-only install folder. The data itself is kept elsewhere.
keep = here / "build" / "keep"
keep.mkdir(parents=True, exist_ok=True)
(keep / "README").write_text("Created so older versions can start; their data is kept in the app data folder.\n")
datas += [(str(keep / "README"), "artifacts/data"), (str(keep / "README"), "artifacts/models")]

a = Analysis(
    [str(here / "server.py")],
    pathex=[str(backend)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    excludes=["tkinter", "matplotlib", "IPython", "pytest", "notebook"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="gridsentry-server",
    console=True,  # the desktop app starts it without a window and keeps its output in a log file
)
coll = COLLECT(exe, a.binaries, a.datas, name="gridsentry-server")
