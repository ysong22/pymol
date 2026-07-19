#!/usr/bin/env python3
"""Generate an APBS electrostatic potential map (.dx) for a structure.

Pipeline: mmCIF -> PDB (gemmi) -> PQR + APBS input (pdb2pqr) -> potential (apbs).
The resulting map is written to data/<structure_id>/volumes/apbs.dx, which the
backend serves at /api/structures/<id>/volume/apbs and the frontend overlays as
+/- isosurfaces.

Requires the APBS toolchain on PATH (not bundled):
    pip install pdb2pqr    # provides pdb2pqr30
    # install APBS from https://github.com/Electrostatics/apbs (provides `apbs`)

Usage:
    python scripts/run_apbs.py <structure_id> [--ff AMBER] [--keep-tmp]
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gemmi  # noqa: E402

from app import config, structures  # noqa: E402


def _require(binary: str) -> str:
    path = shutil.which(binary)
    if not path:
        raise SystemExit(
            f"error: '{binary}' not found on PATH. Install the APBS toolchain "
            "(pip install pdb2pqr; install APBS separately)."
        )
    return path


def run_apbs(structure_id: str, forcefield: str, keep_tmp: bool) -> Path:
    pdb2pqr = _require("pdb2pqr30")
    apbs = _require("apbs")

    cif = structures.ensure_cif(structure_id)
    tmp = Path(tempfile.mkdtemp(prefix=f"apbs_{structure_id}_"))
    pdb_path = tmp / "input.pdb"
    pqr_path = tmp / "input.pqr"
    apbs_in = tmp / "apbs.in"

    # mmCIF -> PDB for the APBS toolchain.
    st = gemmi.read_structure(str(cif))
    st.setup_entities()
    pdb_path.write_text(st.make_pdb_string())

    # pdb2pqr adds charges/radii and emits a ready-to-run APBS input file.
    subprocess.run(
        [pdb2pqr, f"--ff={forcefield}", "--apbs-input", str(apbs_in),
         str(pdb_path), str(pqr_path)],
        check=True,
        cwd=tmp,
    )

    # APBS writes <prefix>.dx; the pdb2pqr-generated input uses "pot" as prefix.
    subprocess.run([apbs, str(apbs_in)], check=True, cwd=tmp)

    produced = next(iter(sorted(tmp.glob("*.dx"))), None)
    if produced is None:
        raise SystemExit("error: APBS did not produce a .dx map")

    out = config.volume_path(structure_id, "apbs")
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(produced, out)

    if not keep_tmp:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("structure_id")
    ap.add_argument("--ff", default="AMBER", help="pdb2pqr force field (default AMBER)")
    ap.add_argument("--keep-tmp", action="store_true")
    args = ap.parse_args()

    out = run_apbs(args.structure_id, args.ff, args.keep_tmp)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
