#!/usr/bin/env python3
"""Add monomer / pentamer / full-capsid assemblies to a structure.

AAV capsids relate 60 VP copies by icosahedral symmetry. This script writes an
mmCIF that declares three named assemblies so the viewer's stepper can show
1 -> 5 -> 60 copies:

  * If the input already declares an assembly (RCSB AAV capsids do), its
    operator list is sliced to the first 1 / 5 / 60 operators.
  * If the input is a bare single VP with no operators, the 60 icosahedral
    rotation operators are synthesized (see app.assembly.icosahedral_operators).
    Note: a bare VP must already sit in the canonical icosahedral frame for the
    capsid to close correctly.

Usage:
    python scripts/build_assembly.py <structure_id> [--output PATH]

By default the augmented mmCIF overwrites data/<structure_id>/structure.cif so
the change is picked up by /api/structures/<id>/assemblies.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gemmi  # noqa: E402
import numpy as np  # noqa: E402

from app import assembly as asm_mod  # noqa: E402
from app import config, structures  # noqa: E402

# "deposited" (asymmetric unit) already provides the single-VP/monomer view, so
# we only add the multi-copy intermediate and the full capsid.
STEPS = [("pentamer", 5), ("full", 60)]


def _operator_from_matrix(name: str, mat: np.ndarray) -> gemmi.Assembly.Operator:
    op = gemmi.Assembly.Operator()
    op.name = name
    op.type = "point symmetry operation"
    t = gemmi.Transform()
    t.mat.fromlist([[float(mat[r][c]) for c in range(3)] for r in range(3)])
    t.vec.fromlist([0.0, 0.0, 0.0])
    op.transform = t
    return op


def _source_generator(st: gemmi.Structure) -> gemmi.Assembly.Gen:
    """Return a generator (chains/subchains + operators) to slice from."""
    if st.assemblies:
        largest = max(
            st.assemblies,
            key=lambda a: sum(len(g.operators) for g in a.generators),
        )
        return largest.generators[0]

    # No declared assembly: synthesize icosahedral operators over all chains.
    gen = gemmi.Assembly.Gen()
    gen.chains.extend([c.name for c in st[0]])
    for i, m in enumerate(asm_mod.icosahedral_operators()):
        gen.operators.append(_operator_from_matrix(str(i + 1), m))
    return gen


def build(structure_id: str, output: Path | None) -> Path:
    cif = structures.ensure_cif(structure_id)
    st = gemmi.read_structure(str(cif))
    st.setup_entities()

    source = _source_generator(st)
    ops = list(source.operators)
    if len(ops) < 60:
        print(f"warning: only {len(ops)} operators available", file=sys.stderr)

    assemblies = []
    for name, count in STEPS:
        gen = gemmi.Assembly.Gen()
        gen.chains.extend(list(source.chains))
        gen.subchains.extend(list(source.subchains))
        for op in ops[:count]:
            gen.operators.append(op)
        a = gemmi.Assembly(name)
        a.generators.append(gen)
        a.oligomeric_details = f"{min(count, len(ops))}-mer"
        assemblies.append(a)

    del st.assemblies[:]
    for a in assemblies:
        st.assemblies.append(a)

    # Non-destructive: never overwrite the canonical structure.cif (doing so
    # previously corrupted subchain references). Default to a sibling file.
    out = output or (config.structure_dir(structure_id) / "synth_assembly.cif")
    out.parent.mkdir(parents=True, exist_ok=True)
    st.make_mmcif_document().write_file(str(out))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("structure_id")
    ap.add_argument("--output", type=Path, default=None)
    args = ap.parse_args()

    out = build(args.structure_id, args.output)
    print(f"wrote {out} with assemblies: {', '.join(n for n, _ in STEPS)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
