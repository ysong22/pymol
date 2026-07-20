"""Headless PyMOL renderer for ray-traced ("publication quality") snapshots.

Run by the backend via the bundled PyMOL interpreter, e.g.:

    /Applications/PyMOL.app/Contents/bin/pymol -cq scripts/pymol_render.py -- \
        --cif data/1lp3/structure.cif --out /tmp/out.png \
        --representation surface --coloring apbs --dx data/1lp3/volumes/apbs.dx

Coloring modes:
  apbs      surface colored by an APBS electrostatic potential map (red -, blue +)
  property  color by a per-residue property JSON (charge/hydrophobicity/...),
            using the same palette + range as the web viewer
  chain     color by chain
  spectrum  rainbow by residue

The render mirrors the web view: it can expand a biological assembly (the caller
passes an already-expanded mmCIF), reproduce the property/APBS coloring, and
match the browser camera via --campos/--camtarget/--camup.
"""
import argparse
import json
import sys

from pymol import cmd

# Palette stops (low -> high), kept in sync with frontend propertyColorTheme.ts.
PALETTES = {
    "sequential": [0x2C7BB6, 0xFFFFBF, 0xD7191C],
    "diverging": [0x2166AC, 0xF7F7F7, 0xB2182B],
    "hydrophobicity": [0xE5F7F7, 0xFC8888, 0xFE1010],
    "electrostatic": [0xB2182B, 0xF7F7F7, 0x2166AC],
}

REP_MAP = {"surface": "surface", "cartoon": "cartoon", "spacefill": "spheres"}


def parse_args(argv):
    p = argparse.ArgumentParser(description="PyMOL ray-traced render")
    p.add_argument("--cif", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--dx", default=None)
    p.add_argument("--property-json", dest="property_json", default=None)
    p.add_argument("--representation", default="surface", choices=list(REP_MAP))
    p.add_argument(
        "--coloring", default="chain", choices=["apbs", "property", "chain", "spectrum"]
    )
    p.add_argument("--width", type=int, default=1200)
    p.add_argument("--height", type=int, default=900)
    p.add_argument("--range", type=float, default=1.0)
    p.add_argument("--campos", default=None)
    p.add_argument("--camtarget", default=None)
    p.add_argument("--camup", default=None)
    p.add_argument("--camradius", type=float, default=50.0)
    args, _ = p.parse_known_args(argv)
    return args


def _interp(stops, t):
    n = len(stops) - 1
    x = max(0.0, min(1.0, t)) * n
    i = min(int(x), n - 1)
    frac = x - i
    c0, c1 = stops[i], stops[i + 1]
    comp = lambda c, sh: (c >> sh) & 0xFF
    return [
        (comp(c0, 16) * (1 - frac) + comp(c1, 16) * frac) / 255.0,
        (comp(c0, 8) * (1 - frac) + comp(c1, 8) * frac) / 255.0,
        (comp(c0, 0) * (1 - frac) + comp(c1, 0) * frac) / 255.0,
    ]


def color_by_property(path):
    data = json.load(open(path))
    stops = PALETTES.get(data.get("palette"), PALETTES["sequential"])
    mn, mx = float(data["min"]), float(data["max"])
    span = (mx - mn) or 1.0

    n_levels = 64
    names = []
    for i in range(n_levels):
        name = f"aav_lvl_{i}"
        cmd.set_color(name, _interp(stops, i / (n_levels - 1)))
        names.append(name)

    # Merge all chains' residue values (asymmetric-unit values apply to every
    # symmetry copy), then color by residue number so all copies match.
    merged = {}
    for _chain, resmap in data.get("values", {}).items():
        merged.update(resmap)

    cmd.color("grey80", "prot")
    for resi, val in merged.items():
        t = (float(val) - mn) / span
        idx = max(0, min(n_levels - 1, int(round(t * (n_levels - 1)))))
        cmd.color(names[idx], f"prot and resi {resi}")


def apply_camera(args):
    """Match only the browser's *orientation*; let PyMOL re-fit distance and
    clipping so the whole object is framed (PyMOL's field-of-view differs from
    Mol*, so copying the raw distance clips the scene to a patch)."""
    if not (args.campos and args.camtarget and args.camup):
        cmd.orient("prot")
        cmd.zoom("prot", buffer=2.0, complete=1)
        return
    try:
        import numpy as np

        pos = np.array([float(x) for x in args.campos.split(",")])
        tgt = np.array([float(x) for x in args.camtarget.split(",")])
        up = np.array([float(x) for x in args.camup.split(",")])
        fwd = tgt - pos
        if np.linalg.norm(fwd) == 0:
            raise ValueError("degenerate camera")
        fwd = fwd / np.linalg.norm(fwd)
        right = np.cross(fwd, up)
        if np.linalg.norm(right) == 0:
            raise ValueError("degenerate up")
        right = right / np.linalg.norm(right)
        true_up = np.cross(right, fwd)
        # PyMOL rotation rows = camera axes in world space: right, up,
        # backward(-fwd, pointing toward the viewer). Distance/clip are
        # placeholders; cmd.zoom fixes framing afterwards.
        view = [
            right[0], right[1], right[2],
            true_up[0], true_up[1], true_up[2],
            -fwd[0], -fwd[1], -fwd[2],
            0.0, 0.0, -100.0,
            tgt[0], tgt[1], tgt[2],
            0.0, 200.0, 0.0,
        ]
        cmd.set_view(view)
        # Preserve the rotation just set, but frame the entire object.
        cmd.zoom("prot", buffer=2.0, complete=1)
    except Exception:
        cmd.orient("prot")
        cmd.zoom("prot", buffer=2.0, complete=1)


def main():
    args = parse_args(sys.argv[1:])

    cmd.reinitialize()
    cmd.load(args.cif, "prot")
    cmd.hide("everything", "prot")
    cmd.show(REP_MAP[args.representation], "prot")

    if args.coloring == "apbs":
        if not args.dx:
            sys.exit("coloring=apbs requires --dx")
        cmd.load(args.dx, "apbs_map")
        r = abs(args.range) or 1.0
        cmd.ramp_new("e_ramp", "apbs_map", [-r, 0.0, r], ["red", "white", "blue"])
        cmd.set("surface_color", "e_ramp", "prot")
        cmd.set("surface_quality", 1)
    elif args.coloring == "property":
        if not args.property_json:
            sys.exit("coloring=property requires --property-json")
        color_by_property(args.property_json)
    elif args.coloring == "spectrum":
        cmd.spectrum("count", "rainbow", "prot")
    else:
        cmd.util.cbc(selection="prot")

    cmd.bg_color("white")
    cmd.set("ray_opaque_background", 1)
    cmd.set("antialias", 2)
    cmd.set("ray_shadows", 1)
    cmd.set("ambient", 0.2)
    cmd.set("specular", 1)

    apply_camera(args)

    cmd.ray(args.width, args.height)
    cmd.png(args.out, dpi=150)


main()
