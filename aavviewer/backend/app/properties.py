"""Per-residue surface-property computation from a structure file.

These properties are computed directly from coordinates/sequence so the pipeline
runs without PyMOL. PyMOL/APBS remain the path for richer, precomputed data
(see scripts/extract_pse.py and scripts/run_apbs.py).

Output JSON schema (per property):
{
  "id": "1lp3",
  "property": "charge",
  "label": "Charge",
  "units": "e",
  "palette": "diverging" | "sequential",
  "min": <float>, "max": <float>,
  "values": { "<chain>": { "<seqid>": <float>, ... }, ... }
}
Values are keyed by author chain id and author residue number (as strings) so
the frontend can map them onto Mol* elements. A property computed on the
asymmetric unit applies to every symmetry copy in the assembly.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

import gemmi
import numpy as np

# Eisenberg normalized consensus hydrophobicity scale (J. Mol. Biol. 179:125-142,
# 1984), the same scale used by PyMOL's Color_h (https://pymolwiki.org/Color_h).
# Higher = more hydrophobic; rendered red -> white to match Color_h.
EISENBERG = {
    "A": 0.62, "R": -2.53, "N": -0.78, "D": -0.90, "C": 0.29, "Q": -0.85,
    "E": -0.74, "G": 0.48, "H": -0.40, "I": 1.38, "L": 1.06, "K": -1.50,
    "M": 0.64, "F": 1.19, "P": 0.12, "S": -0.18, "T": -0.05, "W": 0.81,
    "Y": 0.26, "V": 1.08,
}

# Formal side-chain charge at physiological pH.
FORMAL_CHARGE = {"K": 1.0, "R": 1.0, "H": 0.1, "D": -1.0, "E": -1.0}

PROPERTY_META = {
    "charge": {"label": "Charge (formal)", "units": "e", "palette": "diverging"},
    "hydrophobicity": {
        "label": "Hydrophobicity (Eisenberg / Color_h)",
        "units": "",
        "palette": "hydrophobicity",
    },
    "flexibility": {"label": "Flexibility (B-factor)", "units": "\u00c5\u00b2", "palette": "sequential"},
    "distance": {"label": "Distance from capsid center", "units": "\u00c5", "palette": "sequential"},
}

AVAILABLE_PROPERTIES = list(PROPERTY_META.keys())


def _one_letter(res: gemmi.Residue) -> str:
    code = gemmi.find_tabulated_residue(res.name)
    if code and code.is_amino_acid():
        return gemmi.find_tabulated_residue(res.name).one_letter_code.upper()
    return "X"


def _residue_ca_or_centroid(res: gemmi.Residue) -> np.ndarray | None:
    for atom in res:
        if atom.name == "CA":
            return np.array([atom.pos.x, atom.pos.y, atom.pos.z])
    coords = [[a.pos.x, a.pos.y, a.pos.z] for a in res]
    if not coords:
        return None
    return np.array(coords).mean(axis=0)


def _residue_mean_bfactor(res: gemmi.Residue) -> float | None:
    bs = [a.b_iso for a in res]
    return float(np.mean(bs)) if bs else None


def _iter_polymer_residues(model: gemmi.Model):
    for chain in model:
        for res in chain:
            info = gemmi.find_tabulated_residue(res.name)
            if info and info.is_amino_acid():
                yield chain.name, res


def _capsid_center(st: gemmi.Structure, model: gemmi.Model) -> np.ndarray | None:
    """Center of the assembled particle (icosahedral center), computed by
    expanding the largest biological assembly and averaging CA positions.

    The deposited asymmetric unit is the identity-operator copy, so its
    coordinates share the capsid frame and distances to this center are the
    residues' radial positions (buried core -> outer surface).
    """
    best = None
    best_copies = 0
    for asm in st.assemblies:
        try:
            expanded = gemmi.make_assembly(
                asm, model, gemmi.HowToNameCopiedChain.AddNumber
            )
            copies = len(list(expanded))
        except Exception:
            copies = 0
        if copies > best_copies:
            best_copies = copies
            best = asm
    if best is None:
        return None
    expanded = gemmi.make_assembly(best, model, gemmi.HowToNameCopiedChain.AddNumber)
    pts = []
    for chain in expanded:
        for res in chain:
            info = gemmi.find_tabulated_residue(res.name)
            if info and info.is_amino_acid():
                for atom in res:
                    if atom.name == "CA":
                        pts.append([atom.pos.x, atom.pos.y, atom.pos.z])
    return np.array(pts).mean(axis=0) if pts else None


def compute_property(structure_path: Path, name: str) -> dict:
    """Compute a single per-residue property from a structure file."""
    if name not in PROPERTY_META:
        raise ValueError(f"Unknown property '{name}'. Options: {AVAILABLE_PROPERTIES}")

    st = gemmi.read_structure(str(structure_path))
    st.setup_entities()
    model = st[0]

    # Distance is measured from the assembled particle center (icosahedral
    # center), falling back to the single-VP centroid only if no assembly.
    center = None
    if name == "distance":
        center = _capsid_center(st, model)
    if center is None:
        ca_positions = [
            pos
            for _, res in _iter_polymer_residues(model)
            if (pos := _residue_ca_or_centroid(res)) is not None
        ]
        center = np.mean(ca_positions, axis=0) if ca_positions else np.zeros(3)

    computers: dict[str, Callable[[gemmi.Residue], float | None]] = {
        "charge": lambda res: FORMAL_CHARGE.get(_one_letter(res), 0.0),
        "hydrophobicity": lambda res: EISENBERG.get(_one_letter(res)),
        "flexibility": _residue_mean_bfactor,
        "distance": lambda res: (
            float(np.linalg.norm(p - center))
            if (p := _residue_ca_or_centroid(res)) is not None
            else None
        ),
    }
    compute = computers[name]

    values: dict[str, dict[str, float]] = {}
    all_vals: list[float] = []
    for chain_name, res in _iter_polymer_residues(model):
        val = compute(res)
        if val is None:
            continue
        seqid = str(res.seqid.num)
        values.setdefault(chain_name, {})[seqid] = round(float(val), 4)
        all_vals.append(float(val))

    meta = PROPERTY_META[name]
    if not all_vals:
        vmin, vmax = 0.0, 1.0
    elif meta["palette"] == "diverging":
        bound = max(abs(min(all_vals)), abs(max(all_vals))) or 1.0
        vmin, vmax = -bound, bound
    else:
        vmin, vmax = float(min(all_vals)), float(max(all_vals))

    return {
        "id": structure_path.parent.name,
        "property": name,
        "label": meta["label"],
        "units": meta["units"],
        "palette": meta["palette"],
        "min": round(vmin, 4),
        "max": round(vmax, 4),
        "values": values,
    }


def compute_and_cache(structure_path: Path, name: str, out_path: Path) -> dict:
    data = compute_property(structure_path, name)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data))
    return data
