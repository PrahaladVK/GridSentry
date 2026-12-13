"""Builds the pieces the desktop installer bundles, into desktop/build/.

    python desktop/build.py seed       train the models and build the starting data
    python desktop/build.py server     freeze the API with PyInstaller
    python desktop/build.py frontend   build the dashboard and add the loading screen
    python desktop/build.py all        all three, in that order

Run it with the backend's Python environment, with PyInstaller installed
(desktop/requirements.txt). Then run `npm run tauri build` in desktop/.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

DESKTOP = Path(__file__).resolve().parent
ROOT = DESKTOP.parent
BUILD = DESKTOP / "build"
FRONTEND = ROOT / "frontend"
NPM = "npm.cmd" if sys.platform == "win32" else "npm"


def run(*cmd: str | Path, cwd: Path = ROOT) -> None:
    print("+", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], cwd=cwd, check=True)


def seed() -> None:
    run(sys.executable, DESKTOP / "server.py", "--seed", BUILD / "seed")


def server() -> None:
    run(
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--distpath",
        BUILD / "server",
        "--workpath",
        BUILD / "pyinstaller",
        DESKTOP / "gridsentry-server.spec",
    )


def frontend() -> None:
    if not (FRONTEND / "node_modules").exists():
        run(NPM, "ci", cwd=FRONTEND)
    run(NPM, "run", "build", cwd=FRONTEND)
    shutil.copy(DESKTOP / "loading.html", FRONTEND / "dist" / "loading.html")


STEPS = {"seed": seed, "server": server, "frontend": frontend}

if __name__ == "__main__":
    wanted = sys.argv[1:] or ["all"]
    for name in STEPS if wanted == ["all"] else wanted:
        STEPS[name]()
