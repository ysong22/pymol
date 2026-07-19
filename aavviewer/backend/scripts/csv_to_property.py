#!/usr/bin/env python3
"""Map a per-residue CSV of precomputed values into AAV Viewer property JSON.

Use this when you already have a property computed elsewhere (e.g. an analysis
notebook) as a table of chain/residue/value rows.

Usage:
    python scripts/csv_to_property.py INPUT.csv STRUCTURE_ID PROPERTY_NAME \
        [--label LABEL] [--units UNITS] [--palette diverging|sequential] \
        [--chain-col chain] [--resid-col resid] [--value-col value]

Example CSV:
    chain,resid,value
    A,217,-1.0
    A,218,0.4

Writes data/<structure_id>/properties/<property_name>.json.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv_path", type=Path)
    ap.add_argument("structure_id")
    ap.add_argument("property_name")
    ap.add_argument("--label", default=None)
    ap.add_argument("--units", default="")
    ap.add_argument("--palette", choices=["diverging", "sequential"], default="sequential")
    ap.add_argument("--chain-col", default="chain")
    ap.add_argument("--resid-col", default="resid")
    ap.add_argument("--value-col", default="value")
    args = ap.parse_args()

    values: dict[str, dict[str, float]] = {}
    all_vals: list[float] = []
    with args.csv_path.open() as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            chain = str(row[args.chain_col]).strip()
            resid = str(row[args.resid_col]).strip()
            try:
                val = float(row[args.value_col])
            except (TypeError, ValueError):
                continue
            values.setdefault(chain, {})[resid] = round(val, 4)
            all_vals.append(val)

    if not all_vals:
        print("error: no numeric values parsed from CSV", file=sys.stderr)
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
    n = sum(len(v) for v in values.values())
    print(f"wrote {out} ({n} residues, range [{data['min']}, {data['max']}])")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
