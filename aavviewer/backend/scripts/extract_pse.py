#!/usr/bin/env python3
"""Extract per-residue values from a PyMOL session (.pse) into property JSON.

Mol* cannot read .pse files, so this headless PyMOL script pulls a per-residue
scalar (by default the B-factor column, which is commonly used to carry a mapped
property) out of a session and writes it in the AAV Viewer property JSON schema.

Requires PyMOL (open-source is fine):
    pip install pymol-open-source        # or use a conda/system PyMOL
    # then, using PyMOL's own Python:
    pymol -cq scripts/extract_pse.py -- SESSION.pse STRUCTURE_ID PROPERTY_NAME
    # or, if pymol2 is importable in this venv:
    python scripts/extract_pse.py SESSION.pse STRUCTURE_ID PROPERTY_NAME

Options mirror csv_to_property.py (--label/--units/--palette). Use --source b|q
to read the B-factor (default) or occupancy column.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config  # noqa: E402


def extract(session_path: Path, source: str) -> dict[str, dict[str, float]]:
    try:
        import pymol2
    except ImportError as exc:  # pragma: no cover - depends on PyMOL install
        raise SystemExit(
            "PyMOL not available. Install pymol-open-source or run via "
            "`pymol -cq scripts/extract_pse.py -- ...`."
        ) from exc

    values: dict[str, dict[str, float]] = {}
    with pymol2.PyMOL() as pm:
        cmd = pm.cmd
        cmd.load(str(session_path))
        # One representative atom (CA) per residue keeps this per-residue.
        model = cmd.get_model("name CA and polymer")
        for atom in model.atom:
            chain = atom.chain or "A"
            resi = str(atom.resi)
            values.setdefault(chain, {})[resi] = round(
                float(atom.b if source == "b" else atom.q), 4
            )
    return values


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("session_path", type=Path)
    ap.add_argument("structure_id")
    ap.add_argument("property_name")
    ap.add_argument("--label", default=None)
    ap.add_argument("--units", default="")
    ap.add_argument("--palette", choices=["diverging", "sequential"], default="sequential")
    ap.add_argument("--source", choices=["b", "q"], default="b")
    # PyMOL passes script args after `--`; argparse handles them if invoked
    # directly. When run under `pymol -cq ... --`, sys.argv is already trimmed.
    args = ap.parse_args()

    values = extract(args.session_path, args.source)
    all_vals = [v for chain in values.values() for v in chain.values()]
    if not all_vals:
        print("error: no CA atoms / values found in session", file=sys.stderr)
        return 1

    if args.palette == "diverging":
        bound = max(abs(min(all_vals)), abs(max(all_vals))) or 1.0
        vmin, vmax = -bound, bound
    else:
        vmin, vmax = min(all_vals), max(all_vals)

    data = {
        "id": args.structure_id,
        "property": args.property_name,
        "label": args.label or args.property_name.replace("_", " ").title(),
        "units": args.units,
        "palette": args.palette,
        "min": round(vmin, 4),
        "max": round(vmax, 4),
        "values": values,
    }
    out = config.property_path(args.structure_id, args.property_name)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data))
    print(f"wrote {out} ({len(all_vals)} residues)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
