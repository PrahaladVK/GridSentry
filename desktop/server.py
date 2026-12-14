"""Runs the GridSentry API for the desktop app.

The desktop app starts this (frozen with PyInstaller) and shows the dashboard
once it answers on 127.0.0.1:8000. It keeps the database, models and reports
in the user's app data folder instead of next to the code, which in an
installed app can't be written to.

The same file is used to build every version's desktop app, so it only relies
on what all of them have: `app.config`, `app.main.app` and `seed.py`. Versions
before 0.3.0 can't be told where to keep their data, so their paths are moved
here before the rest of the app imports them.

    gridsentry-server                 run the API
    python server.py --seed DIR       build the data the installer ships with
"""

from __future__ import annotations

import os
import runpy
import shutil
import sys
from pathlib import Path

HOST = "127.0.0.1"
PORT = 8000
# Where the dashboard is served from inside the desktop app, per OS.
DESKTOP_ORIGINS = ["tauri://localhost", "http://tauri.localhost", "https://tauri.localhost"]
VERSION_FILE = "desktop-version.txt"

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"


def _use_data_dir(data_dir: Path) -> None:
    """Point the app's config at `data_dir` before anything else imports it."""
    data_dir.mkdir(parents=True, exist_ok=True)
    os.environ["GRIDSENTRY_ARTIFACTS_DIR"] = str(data_dir)  # read by 0.3.0 and later

    import app.config as config

    default_dir = Path(config.BASE_DIR) / "artifacts"
    for name, value in list(vars(config).items()):
        if isinstance(value, Path) and value.is_relative_to(default_dir):
            setattr(config, name, data_dir / value.relative_to(default_dir))
    for path in (getattr(config, "DATA_DIR", None), getattr(config, "MODEL_DIR", None)):
        if path is not None:
            Path(path).mkdir(parents=True, exist_ok=True)
    config.DATABASE_URL = f"sqlite:///{Path(config.DB_PATH).as_posix()}"


def _install_bundled_data(data_dir: Path, bundled: Path, version: str) -> None:
    """Copy the data the installer ships with, the first time and after each update.

    Every version may store its tables differently, so an update starts from
    the new version's data rather than keeping the old database.
    """
    marker = data_dir / VERSION_FILE
    if marker.exists() and marker.read_text().strip() == version:
        return
    # Copy next to the old data, then swap the folders. Deleting a folder and
    # creating it again straight away fails on Windows while something such as
    # a virus scanner still has the deleted folder open.
    staging = data_dir.with_name(data_dir.name + ".new")
    shutil.rmtree(staging, ignore_errors=True)
    shutil.copytree(bundled, staging)
    (staging / VERSION_FILE).write_text(version)
    for leftover in data_dir.parent.glob(data_dir.name + ".old-*"):
        shutil.rmtree(leftover, ignore_errors=True)
    if data_dir.exists():
        old = data_dir.with_name(f"{data_dir.name}.old-{os.getpid()}")
        try:
            data_dir.rename(old)
        except OSError:
            # Something holds a file in the old data open: replace the files in place.
            shutil.rmtree(data_dir, ignore_errors=True)
            shutil.copytree(staging, data_dir, dirs_exist_ok=True)
            shutil.rmtree(staging, ignore_errors=True)
            return
        shutil.rmtree(old, ignore_errors=True)
    staging.rename(data_dir)


def serve() -> None:
    data_dir = Path(os.environ["GRIDSENTRY_DATA_DIR"])
    bundled = os.environ.get("GRIDSENTRY_BUNDLED_DATA")
    if bundled:
        _install_bundled_data(data_dir, Path(bundled), os.environ.get("GRIDSENTRY_VERSION", "unknown"))
    _use_data_dir(data_dir)

    import uvicorn
    from app.main import app
    from fastapi.middleware.cors import CORSMiddleware

    # Older versions only allow the dev server's origin, so allow the desktop app's too.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=DESKTOP_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    uvicorn.run(app, host=HOST, port=PORT, log_level="info")


def seed(out_dir: Path) -> None:
    """Download the data and train the models into `out_dir`, as `seed.py` does."""
    if out_dir.exists():
        shutil.rmtree(out_dir)
    sys.path.insert(0, str(BACKEND_DIR))
    os.chdir(BACKEND_DIR)
    _use_data_dir(out_dir)
    runpy.run_path(str(BACKEND_DIR / "seed.py"), run_name="__main__")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--seed":
        seed(Path(sys.argv[2]).resolve())
    else:
        serve()
