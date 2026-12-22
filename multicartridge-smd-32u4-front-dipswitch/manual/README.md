# Handleiding: Programmable MULTIROM Cartridge

Dutch user manual for this cartridge (ATmega32U4, SST39SF020, front DIP switch), written in LaTeX. It uses an A4 two-column layout with monochrome line drawings in the style of an assembly manual.

## Building the PDF

You need TeX Live with LuaLaTeX and `latexmk`. The Noto Sans fonts ship with TeX Live.

```sh
make            # or: latexmk
```

The PDF is written to `build/handleiding.pdf`. The `build/` folder is not tracked by git.

## Layout

| Path | Contents |
| --- | --- |
| `handleiding.tex` | Main document |
| `hoofdstukken/` | One file per chapter |
| `stijl/handleiding.sty` | House style: page layout, headings, warning boxes, pictograms, DIP switch drawing, callouts |
| `img/renders/` | Blender line drawings (committed) and their callout anchors (`*-anchors.tex`, generated) |
| `img/studio.png` | Greyscale screenshot of P2000T Cartridge Studio (version 1.1.0) |
| `render/` | Scripts that produce `img/renders/` |

## Regenerating the drawings

```sh
make tekeningen                   # all views
python3 render/render.py omslag   # a single view
```

`render/render.py` builds the scene from the enclosure and PCB exports of the OpenSCAD case project `p2000t-cartridges-openscad`, cartridge `multirom`. It runs `render/scene.py` in Blender. The pictograms (`picto-*`) add the props of `render/props.py`: a stylised P2000T, a laptop and USB-C cables, built from boxes, around the same cartridge model. The views are rendered with Cycles, using the GPU through OptiX or CUDA when available. Freestyle draws the outlines.

The case project must contain these exports:

- `stl/site/*.stl` and `stl/site/pcb_extra_*.stl` (from `scripts/build_site.py`)
- `pcb/*.glb` and `pcb/mesh/meshes.json` (from `scripts/export_pcb.sh multirom`)

| Variable | Default |
| --- | --- |
| `P2000T_CASE_DIR` | `/mnt/d/PROGRAMMING/OpenSCAD/p2000t-cartridges-openscad` |
| `BLENDER` | the newest Windows installation under `C:\Program Files\Blender Foundation`, else `blender` |

Each view writes two files:

- `img/renders/<view>.png`: a greyscale image on white. Its resolution follows the width it is printed at in the manual (20 px/mm).
- `img/renders/<view>-anchors.tex`: TikZ coordinates of the parts the callouts point to, in units of the image width and height.

In the chapters, `\begin{tekening}{width}{renders/<view>}` loads the anchors file. The callout text is set in LaTeX, so a re-render does not move a label away from its part.

The edge-connector traces are removed (only the J1 pads are kept), and the AVR ISP header J3 is drawn unpopulated (DNP), as on the assembled boards.

## Replacing the Studio screenshot

`img/studio.png` is a greyscale copy of the Studio screenshot. The numbered callouts on it are positioned by hand in `hoofdstukken/04-roms-schrijven.tex`, using `\coordinate` lines in units of the image width and height. A screenshot of a newer Studio needs these coordinates updated, and the version in the figure caption too.

The laptop in the `picto-studio` pictogram shows the same screenshot: run `python3 render/render.py picto-studio` after replacing it.
