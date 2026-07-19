# AAV Viewer

Interactive, web-based viewer for AAV capsid surface properties (charge,
hydrophobicity, flexibility, distance, APBS electrostatics), built on
[Mol*](https://molstar.org). The goal is to let colleagues who don't use PyMOL
explore AAV surface-property analyses in interactive 3D instead of static
PowerPoint images.

See the full plan in `.cursor/plans/` at the repo root.

## Features

- Mol* 3D viewer with a clean, approachable control panel (Mol*'s full controls
  are available behind an "Advanced" toggle).
- Structure catalog served by the backend; public AAV capsids are fetched from
  RCSB on demand and cached.
- Assembly stepper: monomer (asymmetric unit) -> pentamer (5) -> full capsid
  (60), driven by icosahedral symmetry.
- Representation toggle: cartoon / surface / spacefill.
- Color by per-residue property (charge, hydrophobicity, flexibility, distance)
  via a custom Mol* color theme, with a synced color legend.
- APBS electrostatics overlaid as +/- isosurfaces.
- Regions of interest (annotations) that focus the camera; measurement mode;
  reset view; shareable-URL state; and a compare window.
- Structure upload with lazily-computed properties.

## Layout

- `frontend/` — React + TypeScript + Vite app embedding the Mol* viewer.
- `backend/` — FastAPI service + data-prep scripts (see `backend/scripts/`).
- `data/` — prepared assets: `<id>/structure.cif`, `<id>/properties/<name>.json`,
  `<id>/volumes/apbs.dx`, plus `manifest.json`. Cached structures/properties are
  gitignored and regenerated on demand.

## Run locally

Backend (FastAPI, port 8010) and frontend (Vite, proxies `/api` -> 8010):

```bash
./dev-backend.sh     # creates backend/.venv, installs deps, runs uvicorn
./dev-frontend.sh    # runs the Vite dev server
```

Open the printed frontend URL in a browser with WebGL (Chrome, Firefox, Safari)
and pick a structure. To point the frontend at a different backend port, set
`AAV_API_PORT` before starting Vite.

## Backend API

- `GET /api/structures` — catalog with per-structure properties/annotations.
- `GET /api/structures/{id}/cif` — mmCIF (fetched/cached from RCSB if needed).
- `GET /api/structures/{id}/assemblies` — selectable assemblies.
- `GET /api/structures/{id}/property/{name}` — per-residue property JSON
  (computed on demand; served from cache/prep scripts if present).
- `GET /api/structures/{id}/volume/{name}` — APBS `.dx` volume.
- `POST /api/upload` — register an uploaded PDB/mmCIF.

## Data-prep scripts (`backend/scripts/`)

Run with the backend venv, e.g. `backend/.venv/bin/python backend/scripts/<x>.py`.

- `compute_properties.py <id> [names…]` — compute charge/hydrophobicity/
  flexibility/distance from coordinates (uses gemmi; no PyMOL needed).
- `csv_to_property.py <csv> <id> <name>` — map a per-residue CSV to property JSON.
- `extract_pse.py <session.pse> <id> <name>` — pull a per-residue scalar from a
  PyMOL session into property JSON (requires PyMOL).
- `run_apbs.py <id>` — mmCIF -> PQR -> APBS potential `.dx` (requires pdb2pqr +
  APBS on PATH).
- `build_assembly.py <id>` — add pentamer/full assemblies (slices existing
  operators, or synthesizes the 60 icosahedral operators for a bare VP).

## Bootstrap structures

| Serotype | PDB |
|----------|-----|
| AAV2     | 1LP3 |
| AAV8     | 2QA0 |
| AAV9     | 3UX1 |
| AAV5     | 3NTT |
| AAV1     | 3NG9 |

These are placeholders for your own analyzed structures, which you can add via
the upload endpoint or by dropping files under `data/<id>/` and listing them in
`manifest.json`.
