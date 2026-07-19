"""AAV Viewer backend API.

Serves structures (with on-demand RCSB caching), computed per-residue property
data, APBS volumes, assembly definitions, and accepts structure uploads.
"""
from __future__ import annotations

import json
import re

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from . import assembly, config, properties, structures

app = FastAPI(title="AAV Viewer API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.DEV_ORIGINS,
    allow_origin_regex=r"http://localhost:\d+",
    allow_methods=["*"],
    allow_headers=["*"],
)

_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def _validate_id(structure_id: str) -> None:
    if not _ID_RE.match(structure_id):
        raise HTTPException(status_code=400, detail="Invalid structure id")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/structures")
def list_structures() -> dict:
    manifest = structures.load_manifest()
    # Advertise computable + cached custom properties per structure.
    for entry in manifest.get("structures", []):
        entry["properties"] = structures.available_properties(entry["id"])
    return manifest


@app.get("/api/structures/{structure_id}/cif")
def get_cif(structure_id: str) -> FileResponse:
    _validate_id(structure_id)
    try:
        path = structures.ensure_cif(structure_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # network / RCSB failure
        raise HTTPException(status_code=502, detail=f"Fetch failed: {exc}") from exc
    return FileResponse(path, media_type="chemical/x-mmcif", filename=f"{structure_id}.cif")


@app.get("/api/structures/{structure_id}/assemblies")
def get_assemblies(structure_id: str) -> dict:
    _validate_id(structure_id)
    try:
        path = structures.ensure_cif(structure_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return assembly.assembly_info(path)


@app.get("/api/structures/{structure_id}/property/{name}")
def get_property(structure_id: str, name: str) -> JSONResponse:
    _validate_id(structure_id)
    _validate_id(name)
    out_path = config.property_path(structure_id, name)
    # Serve any cached property (built-in or custom from prep scripts).
    if out_path.exists():
        return JSONResponse(json.loads(out_path.read_text()))
    if name not in properties.AVAILABLE_PROPERTIES:
        raise HTTPException(status_code=404, detail=f"Unknown property '{name}'")
    try:
        cif = structures.ensure_cif(structure_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    data = properties.compute_and_cache(cif, name, out_path)
    return JSONResponse(data)


@app.get("/api/structures/{structure_id}/volume/{name}")
def get_volume(structure_id: str, name: str) -> FileResponse:
    _validate_id(structure_id)
    _validate_id(name)
    path = config.volume_path(structure_id, name)
    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"No volume '{name}' for '{structure_id}'. Run scripts/run_apbs.py.",
        )
    return FileResponse(path, media_type="application/octet-stream", filename=f"{name}.dx")


@app.post("/api/upload")
async def upload_structure(
    file: UploadFile = File(...),
    structure_id: str | None = None,
) -> dict:
    """Register an uploaded PDB/mmCIF as a new viewable structure.

    Properties are computed lazily on first request, mirroring the bootstrap
    structures. APBS volumes still require scripts/run_apbs.py (needs the APBS
    toolchain).
    """
    filename = file.filename or "upload.cif"
    new_id = structure_id or re.sub(r"[^A-Za-z0-9_-]", "_", filename.rsplit(".", 1)[0])
    _validate_id(new_id)

    cif_path = config.structure_cif_path(new_id)
    cif_path.parent.mkdir(parents=True, exist_ok=True)
    content = await file.read()

    # Convert PDB -> mmCIF if needed so the rest of the pipeline is uniform.
    if filename.lower().endswith((".pdb", ".ent")):
        import gemmi
        st = gemmi.read_structure_from_string(content.decode("utf-8", "ignore"))
        st.setup_entities()
        cif_path.write_text(st.make_mmcif_document().as_string())
    else:
        cif_path.write_bytes(content)

    manifest = structures.load_manifest()
    entries = manifest.setdefault("structures", [])
    if not any(e.get("id") == new_id for e in entries):
        entries.append({"id": new_id, "label": new_id, "uploaded": True})
        structures.save_manifest(manifest)

    return {"id": new_id, "label": new_id}
