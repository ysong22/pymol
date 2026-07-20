"""AAV Viewer backend API.

Serves structures (with on-demand RCSB caching), computed per-residue property
data, APBS volumes, assembly definitions, and accepts structure uploads.
"""
from __future__ import annotations

import json
import re
import subprocess

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from . import assembly, config, properties, structures

_REPRESENTATIONS = {"surface", "cartoon", "spacefill"}
_COLORINGS = {"apbs", "property", "chain", "spectrum"}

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


@app.get("/api/structures/{structure_id}/render")
def render_pymol(
    structure_id: str,
    representation: str = "surface",
    coloring: str = "chain",
    property: str | None = None,
    assembly_id: str | None = None,
    copies: int | None = None,
    width: int = 1200,
    height: int = 900,
    potential_range: float = 1.0,
    campos: str | None = None,
    camtarget: str | None = None,
    camup: str | None = None,
    camradius: float | None = None,
) -> FileResponse:
    """Ray-traced PyMOL render that mirrors the on-screen view.

    Reproduces the browser's assembly (via assembly_id/copies), coloring
    (apbs surface / per-residue property / chain), and camera orientation.
    """
    _validate_id(structure_id)
    if representation not in _REPRESENTATIONS:
        raise HTTPException(status_code=400, detail="Invalid representation")
    if coloring not in _COLORINGS:
        raise HTTPException(status_code=400, detail="Invalid coloring")
    width = max(200, min(width, 3000))
    height = max(200, min(height, 3000))

    pymol = config.pymol_executable()
    if not pymol:
        raise HTTPException(
            status_code=503,
            detail="PyMOL not found. Install PyMOL or set the AAV_PYMOL env var.",
        )
    try:
        cif = structures.ensure_cif(structure_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    out_dir = config.render_dir(structure_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "render.png"
    # Remove any prior render so a failed run can't silently return a stale image.
    out.unlink(missing_ok=True)

    # Expand the biological assembly to match the on-screen multimer (APBS maps
    # only cover one VP, so those stay on the asymmetric unit).
    render_cif = cif
    if assembly_id and coloring != "apbs":
        _validate_id(assembly_id)
        try:
            render_cif = assembly.build_assembly_cif(
                cif, assembly_id, copies, out_dir / "assembly.cif"
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Assembly build failed: {exc}") from exc

    cmd = [
        pymol, "-cq", str(config.SCRIPTS_DIR / "pymol_render.py"), "--",
        "--cif", str(render_cif), "--out", str(out),
        "--representation", representation, "--coloring", coloring,
        "--width", str(width), "--height", str(height),
        "--range", str(potential_range),
    ]
    if coloring == "apbs":
        dx = config.volume_path(structure_id, "apbs")
        if not dx.exists():
            raise HTTPException(
                status_code=404,
                detail=f"No APBS volume for '{structure_id}'. Add data/{structure_id}/volumes/apbs.dx.",
            )
        cmd += ["--dx", str(dx)]
    elif coloring == "property":
        if not property:
            raise HTTPException(status_code=400, detail="coloring=property requires 'property'")
        _validate_id(property)
        prop_path = config.property_path(structure_id, property)
        if not prop_path.exists():
            if property not in properties.AVAILABLE_PROPERTIES:
                raise HTTPException(status_code=404, detail=f"Unknown property '{property}'")
            properties.compute_and_cache(cif, property, prop_path)
        cmd += ["--property-json", str(prop_path)]

    if campos and camtarget and camup:
        cmd += ["--campos", campos, "--camtarget", camtarget, "--camup", camup]
        if camradius:
            cmd += ["--camradius", str(camradius)]

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(status_code=504, detail="PyMOL render timed out") from exc
    if not out.exists():
        tail = (proc.stderr or proc.stdout or "")[-800:]
        raise HTTPException(status_code=500, detail=f"PyMOL render failed: {tail}")
    return FileResponse(
        out,
        media_type="image/png",
        filename=out.name,
        headers={"Cache-Control": "no-store"},
    )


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
