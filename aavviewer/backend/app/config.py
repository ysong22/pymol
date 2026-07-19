"""Filesystem layout and shared configuration for the AAV Viewer backend."""
from __future__ import annotations

from pathlib import Path

# aavviewer/backend/app/config.py -> parents[2] == aavviewer/
AAVVIEWER_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = AAVVIEWER_ROOT / "data"
MANIFEST_PATH = DATA_DIR / "manifest.json"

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
