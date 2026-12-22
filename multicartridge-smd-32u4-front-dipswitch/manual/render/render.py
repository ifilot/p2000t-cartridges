"""Render the monochrome line drawings of the manual in Blender.

    python3 render.py [view ...] [--samples N] [--px-per-mm N]

Needs the enclosure and PCB exports of the OpenSCAD case project
(p2000t-cartridges-openscad, cartridge "multirom"):

    cartridges/multirom/stl/site/*.stl             scripts/build_site.py (assembled
                                                   case frame, without mouse ears)
    cartridges/multirom/pcb/*.glb, pcb/mesh/       scripts/export_pcb.sh multirom

Set P2000T_CASE_DIR to that project (default below) and BLENDER to override the
Blender executable (by default the newest Windows installation, else `blender`).

Writes, next to the manual sources:
    img/renders/<view>.png          greyscale line drawing on white
    img/renders/<view>-anchors.tex  TikZ coordinates of the callout anchors,
                                    in units of the image width and height
"""
import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
MANUAL = HERE.parent
REPO = MANUAL.parents[1]
WORK = REPO / ".render-work" / "manual"
OUTPUT = MANUAL / "img" / "renders"
CASE_DIR = Path(os.environ.get("P2000T_CASE_DIR",
                               "/mnt/d/PROGRAMMING/OpenSCAD/p2000t-cartridges-openscad"))
CARTRIDGE = CASE_DIR / "cartridges" / "multirom"
BOARD = MANUAL.parent / "pcb" / "multicartridge-smd-32u4-front-dipswitch.kicad_pcb"
PCB_ORIGIN = (83.147, 90.145)   # KiCad point at case X 0, Y 0 (multirom/pcb.scad)

# --------------------------------------------------------------------------
# Greys. (grey, toon shading). 1.0 is white. Black parts (ICs, plastic) are a
# mid grey, so that they stand out but their outlines stay visible.
# --------------------------------------------------------------------------
DARK = 0.50
METAL = 0.93
PCB_GREYS = {
    "mat_0": (0.62, True),    # DIP switch body
    "mat_1": (METAL, True),   # metal: pins, can, reset switch frame
    "mat_2": (1.0, True),     # light plastic: DIP actuators, chip capacitor ends
    "mat_3": (DARK, True),    # black plastic: reset button, diode
    "mat_4": (DARK, True),    # IC bodies
    "mat_5": (METAL, True),   # IC leads
    "mat_6": (0.78, False),   # IC markings
    "mat_7": (0.80, True),    # capacitor bodies
    "mat_8": (DARK, True),    # fuse, ferrite bead
    "mat_9": (0.78, False),   # diode band
    "mat_10": (DARK, True),   # ISP header shroud
    "mat_11": (METAL, True),  # ISP header pins
    "mat_12": (METAL, True),  # crystal can
    "mat_13": (0.65, True),   # crystal base
    "mat_14": (0.82, False),  # copper: edge connector fingers only
    "mat_15": (0.82, False),
    "mat_16": (0.45, False),  # silk screen
    "mat_17": (0.45, False),
    "mat_20": (1.0, True),    # board
}

CASE_PARTS = [
    # (file stem, group, grey, toon shading, outlines)
    ("top_main", "top", 1.0, True, True),
    ("top_label_programmable", "top", 0.30, False, False),
    ("top_label_multirom", "top", 0.30, False, False),
    ("top_label_cartridge", "top", 0.30, False, False),
    ("top_namelabel", "top", 0.30, False, False),
    ("bottom_main", "bottom", 1.0, True, True),
    ("bottom_namelabel", "bottom", 0.30, False, False),
]

# lib/pcb_parts.scad bodies, exported by build_site.py, already in the case frame
PCB_EXTRAS = [
    (0, 0.80, True, True),    # PLCC socket
    (1, METAL, True, True),   # socket contacts
    (2, DARK, True, True),    # SST39SF020
    (3, METAL, True, True),   # chip leads
    (4, 0.85, False, False),  # chip marking
    (5, METAL, True, True),   # USB-C shell
    (6, DARK, True, True),    # USB-C tongue
    (7, METAL, True, True),   # USB-C contacts
]

# lib/shell_params.scad: M3 x 6.0 heat-set inserts in the top bosses, M3 x 8
# screws from the bottom (tip Z 6.5, head seat Z 14.5)
HARDWARE = {
    "bosses": [[-40, -30], [40, -30], [-40, 20], [40, 20]],
    "insert_top": 10.7,
    "insert_grey": 0.80,
    "screw_tip": 6.5,
    "screw_seat": 14.5,
    "screw_grey": 0.62,
}

# --------------------------------------------------------------------------
# Views, in Blender coordinates: the top shell faces +Z, the edge connector
# points to +Y and the USB-C side wall is +X. flip turns the assembly upside
# down (180 degrees about Y), as it lies while it is assembled. explode moves a
# group, in the case frame (+Z = towards the bottom shell). print_mm is the
# width the picture is printed at: it sets the resolution and line widths.
# --------------------------------------------------------------------------
TOP = (0.0, 0.0, 1.0)
CONNECTOR_DOWN = (0.0, -1.0, 0.0)
SW1_CASE = (-31.25, 38.75, 0.0)    # middle of the DIP switch, top face of the case
SW2_CASE = (32.86, 39.35, 0.0)     # reset hole, over the plunger of SW2
USB_CASE = (47.0, 7.31, 10.58)     # USB-C opening, outer face of the +X wall
EDGE_CASE = (0.0, -47.0, 9.0)      # edge connector fingers
LABEL_CASE = (0.0, 56.0, 9.0)      # end label
J2_CASE = (37.36, 7.31, 12.2)      # USB-C receptacle (no KiCad model either)
J3_CASE = (16.98, 33.63, 9.0)      # AVR ISP footprint: not populated (DNP)
U2_CASE = (-0.17, -23.52, 13.6)    # PLCC socket + SST39SF020 (no KiCad model: lib/pcb_parts.scad)

PCB_PARTS = ["U3", "Y1", "U6", "U7", "U8", "U4", "U5", "U9",
             "U1", "U10", "U11", "U12", "F1", "R3", "R4"]
BOSS_POINTS = {f"boss{i}": {"case": [x, y, 10.7], "group": "top"}
               for i, (x, y) in enumerate(HARDWARE["bosses"])}

VIEWS = [
    {   # components side of the board (KiCad B side), seen straight on
        "name": "pcb-componentzijde",
        "groups": ["pcb"],
        "direction": (0, 0, -1), "up": CONNECTOR_DOWN,
        "print_mm": 105,
        "anchors": {**{ref: {"ref": ref} for ref in PCB_PARTS},
                    "U2": {"case": U2_CASE, "group": "pcb"},
                    "J2": {"case": J2_CASE, "group": "pcb"},
                    "J3": {"case": J3_CASE, "group": "pcb"},
                    "J1": {"case": EDGE_CASE, "group": "pcb"}},
    },
    {   # switch side of the board (KiCad F side)
        "name": "pcb-schakelzijde",
        "groups": ["pcb"],
        "direction": TOP, "up": CONNECTOR_DOWN,
        "print_mm": 80,
        "anchors": {"SW1": {"ref": "SW1"}, "SW2": {"ref": "SW2"},
                    "J1": {"case": EDGE_CASE, "group": "pcb"},
                    "J2": {"case": J2_CASE, "group": "pcb"}},
    },
    {   # three-quarter view of the components side: title page
        "name": "pcb-3d",
        "groups": ["pcb"], "flip": True,
        "direction": (-0.55, 0.85, 1.05), "up": TOP,
        "print_mm": 150,
    },
    {   # the closed cartridge
        "name": "cartridge-3d",
        "groups": ["top", "pcb", "bottom"],
        "direction": (0.75, 1.0, 0.95), "up": TOP,
        "print_mm": 85,
        "anchors": {"dip": {"case": SW1_CASE}, "reset": {"case": SW2_CASE},
                    "usb": {"case": USB_CASE, "group": "bottom"},
                    "edge": {"case": EDGE_CASE, "group": "pcb"},
                    "label": {"case": LABEL_CASE}},
    },
    {   # title page: the closed cartridge, large
        "name": "omslag",
        "groups": ["top", "pcb", "bottom"],
        "direction": (0.75, 1.0, 0.95), "up": TOP,
        "print_mm": 160,
        "outline_mm": 0.35, "detail_mm": 0.16,
    },
    {   # top face: DIP switch window and reset hole
        "name": "cartridge-bovenaanzicht",
        "groups": ["top", "pcb", "bottom"],
        "direction": TOP, "up": CONNECTOR_DOWN,
        "print_mm": 70,
        "anchors": {"dip": {"case": SW1_CASE}, "reset": {"case": SW2_CASE},
                    "edge": {"case": (0.0, -55.0, 9.0), "group": "bottom"},
                    "label": {"case": (0.0, 54.0, 0.0)}},
    },
    {   # the +X wall with the USB-C port
        "name": "cartridge-zijaanzicht",
        "groups": ["top", "pcb", "bottom"],
        "direction": (1, 0, 0), "up": TOP,
        "print_mm": 85,
        "anchors": {"usb": {"case": USB_CASE, "group": "bottom"}},
    },
    {   # assembly 1: heat-set inserts into the top shell
        "name": "montage-1-inzetstukken",
        "groups": ["top", "inserts"], "flip": True,
        "direction": (-0.6, 0.75, 1.1), "up": TOP,
        "explode": {"inserts": (0, 0, 16)},
        "print_mm": 80,
        "anchors": {**BOSS_POINTS,
                    **{f"insert{i}": {"case": [x, y, 10.7 + 16 + 0.0], "group": "top"}
                       for i, (x, y) in enumerate(HARDWARE["bosses"])}},
    },
    {   # assembly 2: the board, switch side down, into the top shell
        "name": "montage-2-printplaat",
        "groups": ["top", "inserts", "pcb"], "flip": True,
        "direction": (-0.6, 0.75, 1.1), "up": TOP,
        "explode": {"pcb": (0, 0, 24)},
        "print_mm": 80,
        "anchors": {"pcb": {"case": (0.0, 0.0, 9.0 + 24), "group": "top"},
                    "seat": {"case": (0.0, 0.0, 9.0), "group": "top"},
                    "dipwin": {"case": (SW1_CASE[0], SW1_CASE[1], 7.4), "group": "top"}},
    },
    {   # assembly 3: bottom shell and screws
        "name": "montage-3-schroeven",
        "groups": ["top", "inserts", "pcb", "bottom", "screws"], "flip": True,
        "direction": (-0.6, 0.75, 1.1), "up": TOP,
        "explode": {"bottom": (0, 0, 26), "screws": (0, 0, 50)},
        "print_mm": 80,
        "anchors": {**{f"screw{i}": {"case": [x, y, 18 + 50], "group": "top"}
                       for i, (x, y) in enumerate(HARDWARE["bosses"])},
                    **{f"hole{i}": {"case": [x, y, 20 + 26], "group": "top"}
                       for i, (x, y) in enumerate(HARDWARE["bosses"])},
                    "shell": {"case": (0.0, 0.0, 20 + 26), "group": "top"},
                    "shellseat": {"case": (0.0, 0.0, 20), "group": "top"}},
    },
]


def program():
    if "BLENDER" in os.environ:
        return os.environ["BLENDER"]
    windows = sorted(Path("/mnt/c/Program Files").glob("Blender Foundation/Blender*/blender.exe"))
    return str(windows[-1]) if windows else shutil.which("blender") or "blender"


def native(blender, path):
    if str(blender).lower().endswith(".exe"):
        return subprocess.check_output(["wslpath", "-w", str(path)], text=True).strip()
    return str(path)


def require(path):
    if not path.is_file():
        raise SystemExit(f"Missing {path}: see the docstring of {Path(__file__).name}")
    return path


def finger_pads():
    """Rectangles [xmin, xmax, ymin, ymax] of the edge connector pads (J1), in
    the case frame: the only copper the drawings show."""
    # the KiCad reader of the gallery renderer (render/render.py at the repo root)
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("gallery_render", REPO / "render" / "render.py")
    gallery = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gallery)
    children, footprints, get = gallery.children, gallery.footprints, gallery.get
    property_value = gallery.property_value
    text = BOARD.read_text(encoding="utf-8")
    for fp, _, _ in footprints(text):
        if property_value(fp, "Reference") != "J1":
            continue
        fx, fy = map(float, get(fp, "at")[1:3])
        rects = []
        for pad in children(fp, "pad"):
            px, py = map(float, get(pad, "at")[1:3])
            w, h = map(float, get(pad, "size")[1:3])
            x0, y0 = PCB_ORIGIN[0] - (fx + px), PCB_ORIGIN[1] - (fy + py)
            rects.append([x0 - w / 2, x0 + w / 2, y0 - h / 2, y0 + h / 2])
        return rects
    raise SystemExit(f"{BOARD.name}: no J1")


def config(blender, args):
    pcb_dir = CARTRIDGE / "pcb"
    roles = {Path(m["file"]).stem: m["role"]
             for m in json.load(open(require(pcb_dir / "mesh" / "meshes.json")))}
    echo = require(CARTRIDGE / "stl" / "site" / "site.echo").read_text()
    pcb_matrix = json.loads(echo[echo.index("SITE") + 4:].rstrip().rstrip('"'))[0]
    return {
        "glb": native(blender, require(pcb_dir / "multicartridge-smd-32u4-front-dipswitch.glb")),
        "pcb_matrix": pcb_matrix,
        "pcb_roles": roles,
        "pcb_greys": PCB_GREYS,
        "finger_pads": finger_pads(),
        "case_parts": [
            {"path": native(blender, require(CARTRIDGE / "stl" / "site" /
                                             f"p2000t-multirom-{stem}.stl")),
             "group": group, "grey": grey, "shade": shade, "lines": lines}
            for stem, group, grey, shade, lines in CASE_PARTS],
        "pcb_extras": [
            {"path": native(blender, require(CARTRIDGE / "stl" / "site" / f"pcb_extra_{i}.stl")),
             "grey": grey, "shade": shade, "lines": lines}
            for i, grey, shade, lines in PCB_EXTRAS],
        "hardware": HARDWARE,
        "dnp": ["J3"],
        "views": VIEWS,
        "only": args.views,
        "samples": args.samples,
        "px_per_mm": args.px_per_mm,
        "outline_mm": 0.25,
        "detail_mm": 0.12,
        "out_dir": native(blender, WORK / "frames"),
        "debug_refs": ["SW1", "SW2", "U3", "Y1"] if args.debug else [],
    }


def anchors_tex(meta):
    lines = [f"% Generated by render/render.py from {meta['name']}.png: do not edit.",
             f"% Coordinates in units of the image width (x) and height (y), origin bottom left."]
    for name, (x, y) in sorted(meta["anchors"].items()):
        lines.append(f"\\coordinate ({name}) at ({x:.4f},{y:.4f});")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("views", nargs="*", help="views to render (default: all)")
    parser.add_argument("--samples", type=int, default=32)
    parser.add_argument("--px-per-mm", type=float, default=20.0)
    parser.add_argument("--debug", action="store_true", help="print part positions in the case frame")
    args = parser.parse_args()
    unknown = set(args.views) - {v["name"] for v in VIEWS}
    if unknown:
        raise SystemExit(f"Unknown views: {', '.join(sorted(unknown))}")

    blender = program()
    (WORK / "frames").mkdir(parents=True, exist_ok=True)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    cfg = WORK / "config.json"
    cfg.write_text(json.dumps(config(blender, args), indent=1), encoding="utf-8")
    subprocess.run([blender, "-b", "--factory-startup", "--python-exit-code", "1",
                    "--python", native(blender, HERE / "scene.py"), "--", native(blender, cfg)],
                   check=True)

    for view in VIEWS:
        if args.views and view["name"] not in args.views:
            continue
        frame = WORK / "frames" / f"{view['name']}.png"
        with Image.open(frame) as rgba:
            white = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            white.alpha_composite(rgba.convert("RGBA"))
            white.convert("L").save(OUTPUT / f"{view['name']}.png", optimize=True,
                                    dpi=(args.px_per_mm * 25.4,) * 2)
        meta = json.loads((WORK / "frames" / f"{view['name']}.json").read_text())
        if meta["anchors"]:
            (OUTPUT / f"{view['name']}-anchors.tex").write_text(anchors_tex(meta), encoding="utf-8")
        print(f"wrote img/renders/{view['name']}.png", flush=True)


if __name__ == "__main__":
    main()
