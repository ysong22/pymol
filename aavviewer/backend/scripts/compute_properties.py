#!/usr/bin/env python3
"""Compute per-residue surface properties for a structure and write JSON.

Usage:
    python -m scripts.compute_properties <structure_id> [property ...]
    python scripts/compute_properties.py <structure_id> [property ...]

Examples:
    # Compute all properties for a bootstrap/uploaded structure (id must exist
    # in data/manifest.json; the cif is fetched/created on demand).
    python scripts/compute_properties.py 1lp3

    # Compute a specific subset.
    python scripts/compute_properties.py 1lp3 charge hydrophobicity

Output is written to data/<structure_id>/properties/<name>.json and is the same
JSON the backend serves at /api/structures/<id>/property/<name>.
"""
from __future__ import annotations

import sys
from pathlib import Path

# Allow running as a plain script (python scripts/compute_properties.py ...).
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, properties, structures  # noqa: E402


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2

    structure_id = argv[0]
    names = argv[1:] or properties.AVAILABLE_PROPERTIES

    try:
        cif = structures.ensure_cif(structure_id)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    for name in names:
        if name not in properties.AVAILABLE_PROPERTIES:
            print(f"skip: unknown property '{name}'", file=sys.stderr)
            continue
        out = config.property_path(structure_id, name)
        data = properties.compute_and_cache(cif, name, out)
        n = sum(len(v) for v in data["values"].values())
        print(f"{name:15s} -> {out}  ({n} residues, range [{data['min']}, {data['max']}])")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
