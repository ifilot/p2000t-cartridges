"""Export cartridge CAD data and render it in Blender on the RTX 5090."""
import argparse
import concurrent.futures
import json
import os
import re
import shutil
import struct
import subprocess
from collections import Counter
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".render-work"
BOARD_32U4 = "multicartridge-smd-32u4-front-dipswitch"
USB_MODEL = ROOT / BOARD_32U4 / "pcb/components/HRO  TYPE-C-31-M-12.step"
LAYERS = tuple(f"{side}.{layer}" for side in "FB" for layer in ("Cu", "Mask", "SilkS"))
GEOMETRY_ONLY = ("TestPoint:", "Jumper:", "Symbol:")

TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|[()]|[^\s()"]+')


def children(node, *names):
    return [entry for entry in node if isinstance(entry, list) and entry[0] in names]


def get(node, *names):
    return next(iter(children(node, *names)), [None])


def property_value(node, name):
    return next(entry[2] for entry in children(node, "property", "fp_text")
                if entry[1].lower() == name.lower())


def footprints(text):
    """Read both legacy modules and current footprints while retaining their spans."""
    stack = []
    start = None
    for match in TOKEN.finditer(text):
        value = match[0]
        if value == "(":
            if len(stack) == 1:
                start = match.start()
            stack.append([])
        elif value == ")":
            node = stack.pop()
            if len(stack) == 1 and node[0] in ("footprint", "module"):
                yield node, start, match.end()
            if len(stack) > 1:
                stack[-1].append(node)
        else:
            stack[-1].append(value[1:-1] if value.startswith('"') else value)


def program(var, windows_glob, executable):
    if var in os.environ:
        return os.environ[var]
    windows = sorted(Path("/mnt/c/Program Files").glob(windows_glob))
    return str(windows[-1]) if windows else shutil.which(executable) or executable


def native(program, path):
    if str(program).lower().endswith(".exe"):
        return subprocess.check_output(["wslpath", "-w", str(path)], text=True).strip().replace("\\", "/")
    return str(path)


def run(command):
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if result.returncode:
        raise RuntimeError(f"{' '.join(command)}\n{result.stdout}")
    return result.stdout


def model_entry(kicad, path, z):
    return (f'(model "{native(kicad, path)}" (offset (xyz 0 0 {z})) '
            '(scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))')


def drill_width(pad):
    dimensions = get(pad, "drill")[1:]
    if dimensions[0] == "oval":
        return min(map(float, dimensions[1:3]))
    return float(dimensions[0])


def prepare_board(source, target, kicad, library):
    text = source.read_text(encoding="utf-8")
    edits = []
    inventory = {}
    is_32u4 = source.stem == BOARD_32U4
    for fp, start, end in footprints(text):
        name = fp[1]
        ref = property_value(fp, "Reference")
        attr = get(fp, "attr")[1:]
        block = text[start:end]
        if is_32u4 and ref == "J3" and "dnp" not in attr:
            # Keep the ISP pads and silkscreen in the export of the unpopulated footprint.
            block, count = re.subn(r"(\(attr[^)]*)(\))", r"\1 dnp\2", block, count=1)
            if count != 1:
                raise ValueError(f"{source.name} {ref}: footprint has no attributes")
            edits.append((start, end, block))
            continue
        if ("dnp" in attr or "board_only" in attr or name.startswith(GEOMETRY_ONLY)
                or name.endswith(":p2000t_cartridge_edge")):
            continue

        record = {
            "value": property_value(fp, "Value"),
            "at": list(map(float, get(fp, "at")[1:])),
            "side": get(fp, "layer")[1][0],
            "pads": [list(map(float, get(pad, "at")[1:3])) + [drill_width(pad)]
                     for pad in children(fp, "pad") if pad[2] == "thru_hole"],
            "models": [],
        }
        inventory[ref] = record
        for model in children(fp, "model"):
            original = model[1]
            filename = original.split("}/")[-1]
            path = (library / filename).with_suffix(".step")
            replacement = ""
            if filename.startswith("Package_LCC.3dshapes/PLCC-32_THT-Socket"):
                record["custom"] = "plcc"
            elif filename.startswith("Socket.3dshapes/DIP_Socket-32_"):
                record["custom"] = "zif"
            elif filename.endswith("/SW_Tactile_SKHH_Angled.wrl"):
                record["custom"] = "tactile"
            else:
                if filename.endswith("/USB_C_Receptacle_HRO_TYPE-C-31-M-12.step"):
                    path = USB_MODEL
                    # The supplied STEP is oriented along its insertion axis.
                    # Seat its tabs on the shield pads and centre it on J2.
                    block = re.sub(r'(\(offset\s*\(xyz) 0 0 0', r'\1 -4.47 -3.65 0', block)
                    block = re.sub(r'(\(rotate\s*\(xyz) 0 0 0', r'\1 -90 0 0', block)
                elif is_32u4 and ref == "Y1":
                    path = path.with_name("Crystal_HC49-4H_Vertical.step")
                elif name.startswith("Capacitor_SMD:C_0805") and ref.startswith("R"):
                    path = library / "Resistor_SMD.3dshapes/R_0805_2012Metric.step"
                if not path.is_file():
                    raise FileNotFoundError(f"{source.name} {ref}: {path}")
                replacement = native(kicad, path)
                record["models"].append(path.stem)
            if replacement:
                block = block.replace(original, replacement)
            else:
                block, count = re.subn(r'\(model\s+"?' + re.escape(original) + r'"?\s*'
                                       r'(?:\s*\(\w+\s+\(xyz[^)]*\)\s*\)){3}\s*\)', "", block)
                if count != 1:
                    raise ValueError(f"{ref}: could not remove the missing model")

            if filename.startswith("Package_DIP.3dshapes/") and path.stem.endswith("_Socket"):
                chip = path.with_name(path.stem.removesuffix("_Socket") + ".step")
                if not chip.is_file():
                    raise FileNotFoundError(chip)
                block = block[:-1] + model_entry(kicad, chip, 3.2) + ")"
                record["models"].append(chip.stem)
        if not record["models"] and "custom" not in record:
            raise ValueError(f"{source.name} {ref}: component has no model")
        edits.append((start, end, block))

    for start, end, block in reversed(edits):
        text = text[:start] + block + text[end:]
    target.write_text(text, encoding="utf-8")
    return inventory


def rasterize(svg):
    width = float(re.search(r'width="([\d.]+)mm"', svg.read_text(encoding="utf-8"))[1])
    raw = subprocess.check_output(["rsvg-convert", "-w", str(round(width * 40)), str(svg)])
    layer = Image.open(BytesIO(raw)).getchannel("A")
    layer.save(svg.with_suffix(".png"))
    if svg.stem.endswith(".Cu"):
        layer.filter(ImageFilter.GaussianBlur(2)).save(svg.with_suffix(".soft.png"))


def audit_glb(path, inventory):
    with path.open("rb") as stream:
        magic, _, _, length, chunk = struct.unpack("<4sIII4s", stream.read(20))
        if (magic, chunk) != (b"glTF", b"JSON"):
            raise ValueError(f"Invalid GLB: {path}")
        nodes = json.loads(stream.read(length))["nodes"]
    names = Counter(node.get("name") for node in nodes if node.get("children"))
    missing = {ref for ref, part in inventory.items() if len(part["models"]) > names[ref]}
    if missing:
        raise ValueError(f"{path.parent.name}: KiCad omitted {sorted(missing)}")


def export(source, slug, kicad, library):
    work = WORK / slug
    work.mkdir(parents=True, exist_ok=True)
    board = work / source.name
    inventory = prepare_board(source, board, kicad, library)
    glb = work / "board.glb"
    project = source.with_suffix(".kicad_pro")
    if project.is_file():
        shutil.copyfile(project, work / project.name)
    pcb_export = [kicad, "pcb", "export"]
    input_file = native(kicad, board)
    log = run([*pcb_export, "glb", "-f", "--no-dnp", "--cut-vias-in-body", "--user-origin", "0x0",
               "-o", native(kicad, glb), input_file])
    if "Could not add 3D model" in log:
        raise RuntimeError(log)
    audit_glb(glb, inventory)
    for layer in LAYERS:
        svg = work / f"{layer}.svg"
        run([*pcb_export, "svg", "--mode-single", "--black-and-white", "--exclude-drawing-sheet",
             "--page-size-mode", "2", "--drill-shape-opt", "0", "-l", layer,
             "-o", native(kicad, svg), input_file])
        rasterize(svg)
    (work / "parts.json").write_text(json.dumps(inventory, indent=2))
    print(f"{slug} exported with {len(inventory)} component footprints", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("boards", nargs="*", help="cartridge directory names (default: all)")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--samples", type=int, default=96)
    parser.add_argument("--reuse-exports", action="store_true")
    args = parser.parse_args()
    boards = {}
    for path in sorted(ROOT.glob("multicartridge*/**/*.kicad_pcb")):
        slug = path.relative_to(ROOT).parts[0]
        if path.stem in ("dipswitch-plate", "flexconnector"):
            slug = path.stem
        boards[slug] = path

    accessories = ("dipswitch-plate", "flexconnector")
    selected = args.boards or [slug for slug in boards if slug not in accessories]
    needed = set(selected)
    if any(slug in selected for slug in ("multicartridge-tht-top-dipswitch",
                                         "multicartridge-smd-top-dipswitch")):
        needed.update(accessories)

    kicad = program("KICAD_CLI", "KiCad/*/bin/kicad-cli.exe", "kicad-cli")
    default_library = (Path(kicad).resolve().parents[1] / "share/kicad/3dmodels"
                       if kicad.lower().endswith(".exe") else Path("/usr/share/kicad/3dmodels"))
    library = Path(os.environ.get("KICAD_MODELS", default_library))
    if not args.reuse_exports:
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda slug: export(boards[slug], slug, kicad, library), sorted(needed)))

    blender = program("BLENDER", "Blender Foundation/Blender*/blender.exe", "blender")
    frames = WORK / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    output = ROOT / "img" / "renders"
    output.mkdir(parents=True, exist_ok=True)
    print("Rendering " + ", ".join(selected), flush=True)
    subprocess.run([blender, "-b", "--factory-startup", "--python-exit-code", "1",
                    "--python", native(blender, ROOT / "render/scene.py"), "--",
                    native(blender, WORK), native(blender, frames), str(args.width),
                    str(args.samples), *selected], check=True)
    for slug in selected:
        with Image.open(frames / f"{slug}-rear.png") as frame:
            frame.save(output / f"{slug}-rear.jpg", quality=95, subsampling=0, optimize=True)


if __name__ == "__main__":
    main()
