"""Structure catalog: manifest loading and on-demand mmCIF fetch/caching."""
from __future__ import annotations

import json
from pathlib import Path

import httpx

from . import config


def load_manifest() -> dict:
    if not config.MANIFEST_PATH.exists():
        return {"structures": []}
    return json.loads(config.MANIFEST_PATH.read_text())


def save_manifest(manifest: dict) -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    config.MANIFEST_PATH.write_text(json.dumps(manifest, indent=2))


def get_entry(structure_id: str) -> dict | None:
    for entry in load_manifest().get("structures", []):
        if entry.get("id") == structure_id:
            return entry
    return None


def available_properties(structure_id: str) -> list[dict]:
    """Built-in computable properties plus any cached custom property files
    (e.g. produced by csv_to_property.py / extract_pse.py)."""
    from . import properties as props_mod  # avoid import cycle at module load

    metas: dict[str, dict] = {
        name: {"name": name, **props_mod.PROPERTY_META[name]}
        for name in props_mod.AVAILABLE_PROPERTIES
    }
    props_dir = config.structure_dir(structure_id) / "properties"
    if props_dir.exists():
        for path in sorted(props_dir.glob("*.json")):
            name = path.stem
            if name in metas:
                continue
            try:
                data = json.loads(path.read_text())
            except (json.JSONDecodeError, OSError):
                continue
            metas[name] = {
                "name": name,
                "label": data.get("label", name),
                "units": data.get("units", ""),
                "palette": data.get("palette", "sequential"),
            }
    return list(metas.values())


def ensure_cif(structure_id: str) -> Path:
    """Return a local mmCIF path, downloading from RCSB on first access.

    A structure entry may specify a `pdb_id` (public bootstrap) or ship its own
    `structure.cif` (uploaded/analyzed data). Uploaded files are used as-is.
    """
    cif_path = config.structure_cif_path(structure_id)
    if cif_path.exists():
        return cif_path

    entry = get_entry(structure_id)
    if entry is None:
        raise FileNotFoundError(f"Unknown structure id '{structure_id}'")

    pdb_id = entry.get("pdb_id")
    if not pdb_id:
        raise FileNotFoundError(
            f"No cached cif and no pdb_id for '{structure_id}'"
        )

    url = config.RCSB_CIF_URL.format(pdb_id=pdb_id.upper())
    cif_path.parent.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=60.0, follow_redirects=True) as client:
        resp = client.get(url)
        resp.raise_for_status()
        cif_path.write_bytes(resp.content)
    return cif_path
