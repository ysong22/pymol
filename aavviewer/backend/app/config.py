"""Filesystem layout and shared configuration for the AAV Viewer backend."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

# aavviewer/backend/app/config.py -> parents[2] == aavviewer/
AAVVIEWER_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = AAVVIEWER_ROOT / "data"
MANIFEST_PATH = DATA_DIR / "manifest.json"
SCRIPTS_DIR = AAVVIEWER_ROOT / "backend" / "scripts"

# Headless PyMOL used for ray-traced ("publication quality") renders. Override
# with the AAV_PYMOL env var; defaults to the macOS PyMOL.app bundle, then PATH.
_DEFAULT_PYMOL = "/Applications/PyMOL.app/Contents/bin/pymol"


def pymol_executable() -> str | None:
    env = os.environ.get("AAV_PYMOL")
    if env and Path(env).exists():
        return env
    if Path(_DEFAULT_PYMOL).exists():
        return _DEFAULT_PYMOL
    return shutil.which("pymol")

# RCSB provides deposited coordinates in mmCIF; used to bootstrap the viewer
# before private/analyzed structures are wired in.
RCSB_CIF_URL = "https://files.rcsb.org/download/{pdb_id}.cif"

# CORS origins for the Vite dev server (default + fallback ports).
DEV_ORIGINS = [
    "http://localhost:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:5174",
]


def structure_dir(structure_id: str) -> Path:
    return DATA_DIR / structure_id


def structure_cif_path(structure_id: str) -> Path:
    return structure_dir(structure_id) / "structure.cif"


def property_path(structure_id: str, name: str) -> Path:
    return structure_dir(structure_id) / "properties" / f"{name}.json"


def volume_path(structure_id: str, name: str) -> Path:
    return structure_dir(structure_id) / "volumes" / f"{name}.dx"


def render_dir(structure_id: str) -> Path:
    return structure_dir(structure_id) / "renders"
