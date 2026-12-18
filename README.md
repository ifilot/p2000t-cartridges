# P2000T Cartridges

[![Discord](https://img.shields.io/discord/1167925678868541451?logo=discord&logoColor=white)](https://discord.gg/YtzJTWYAxy)

Homebrew MultiROM cartridges for SLOT1 on the Philips P2000T. Each stores several programs on one parallel memory chip and uses a DIP switch to select a 16 KiB bank.

## Cartridge gallery

The Blender renders show the populated rear of each PCB with the enclosure removed. Select an image for a closer look.

| 512 KiB cartridges | |
| --- | --- |
| [![Rear of the through-hole SST39SF040 cartridge with its separate switch plate and flex PCB](img/renders/multicartridge-tht-top-dipswitch-rear.jpg)](img/renders/multicartridge-tht-top-dipswitch-rear.jpg) | [![Rear of the surface-mount SST39SF040 cartridge with its separate switch plate and flex PCB](img/renders/multicartridge-smd-top-dipswitch-rear.jpg)](img/renders/multicartridge-smd-top-dipswitch-rear.jpg) |
| **SST39SF040 · Through-hole · 32 × 16 KiB**<br>Top DIP switch on a separate plate. The 74HC123 debounces the soft-reset switch.<br>[PCB](multicartridge-tht-top-dipswitch/pcb/p2000t-multicartridge) · [Print files](multicartridge-tht-top-dipswitch/case) | **SST39SF040 · Surface-mount · 32 × 16 KiB**<br>Surface-mount logic with a through-hole PLCC socket. Uses the same switch plate and enclosure as the through-hole version.<br>[PCB](multicartridge-smd-top-dipswitch/pcb) · [Print files](multicartridge-tht-top-dipswitch/case) |
| [![Rear of the SST39SF040 surface-mount kit with the flash chip and logic installed](img/renders/multicartridge-smd-rear.jpg)](img/renders/multicartridge-smd-rear.jpg) | [![Rear of the ZIF cartridge with its lever socket and DIP flash chip](img/renders/multicartridge-zif-rear.jpg)](img/renders/multicartridge-zif-rear.jpg) |
| **SST39SF040 · Surface-mount kit · 32 × 16 KiB**<br>On-board DIP switch. Order the surface-mount parts preassembled and solder the through-hole parts yourself.<br>[PCB](multicartridge-smd/pcb) · [Print files](multicartridge-smd/cases) | **SST39SF040 · ZIF socket · 32 × 16 KiB**<br>Lever-operated socket for swapping the flash chip, plus a soft-reset switch.<br>[PCB](multicartridge-zif/pcb/p2000t-multicartridge-zif) · [Print files](multicartridge-zif/case) |

| 64–256 KiB cartridges | |
| --- | --- |
| [![Rear of the W27C512 cartridge with through-hole ICs installed](img/renders/multicartridge-w27c512-rear.jpg)](img/renders/multicartridge-w27c512-rear.jpg) | [![Rear of the SST39SF010 cartridge with its socketed flash chip](img/renders/multicartridge-sst39sf010-rear.jpg)](img/renders/multicartridge-sst39sf010-rear.jpg) |
| **W27C512 · Through-hole · 4 × 16 KiB**<br>Two-way DIP switch bank selector and a simple circuit without soft reset.<br>[PCB](multicartridge-w27c512/pcb) · [Print files](multicartridge-w27c512/cases) | **SST39SF010 · Through-hole · 8 × 16 KiB**<br>Socketed PLCC flash and a three-way DIP switch bank selector.<br>[PCB](multicartridge-sst39sf010/pcb) · [Print files](multicartridge-sst39sf010/cases) |
| [![Rear of the top-button cartridge with the SST39SF020 and right-angle reset button](img/renders/multicartridge-sst39sf010-topbutton-rear.jpg)](img/renders/multicartridge-sst39sf010-topbutton-rear.jpg) | [![Rear of the ATmega32U4 cartridge with its side-mounted USB-C port and socketed flash chip](img/renders/multicartridge-smd-32u4-front-dipswitch-rear.jpg)](img/renders/multicartridge-smd-32u4-front-dipswitch-rear.jpg) |
| **SST39SF020 · Top reset button · 16 × 16 KiB**<br>Four-way DIP switch and a right-angle reset button at the top edge.<br>[PCB](multicartridge-sst39sf010-topbutton/multicartridge-sst39sf010-topbutton) | **SST39SF020 · ATmega32U4 and USB-C · 16 × 16 KiB**<br>USB-C port and a front-mounted DIP switch. The AVR ISP footprint is unpopulated.<br>[PCB](multicartridge-smd-32u4-front-dipswitch/pcb) · [Print files](multicartridge-smd-32u4-front-dipswitch/case) |

## Building a cartridge

- Start with the through-hole SST39SF040 if you want all 32 banks and straightforward hand soldering.
- For either top DIP switch variant, connect the [switch plate](multicartridge-tht-top-dipswitch/pcb/dipswitch-plate) with six wires or the [flex PCB](multicartridge-tht-top-dipswitch/pcb/flexconnector).
- When ordering PCBs, specify an ENIG finish, gold fingers and a 30° chamfer on the edge connector.
- For SST39SF0x0 chips, use the [Raspberry Pi Pico flasher](https://github.com/ifilot/pico-sst39sf0x0-programmer) and see the [ready-made ROM packs](https://github.com/ifilot/p2000t-rompacks).
- For the enclosures, use a 0.4 mm nozzle, 0.20–0.25 mm layers and 10–20% infill. The mouse ears on the supplied print files help prevent warping.

## Regenerating the gallery

Run `python3 render/render.py` with KiCad 10 and its STEP model library, Blender with Cycles, `rsvg-convert` and Pillow. The script can call the Windows installations of KiCad and Blender from WSL and uses the RTX 5090 through OptiX or CUDA. Set `KICAD_CLI`, `KICAD_MODELS` or `BLENDER` to override tool and library paths. The ZIF socket and right-angle reset switch use simplified models fitted to the footprints.

The PLCC-32 socket and flash package models follow the manufacturer drawings. [Assmann socket drawing](https://www.assmann-wsw.com/fileadmin/datasheets/ASS_0981_CO.pdf#page=2) · [Microchip package drawing](https://ww1.microchip.com/downloads/aemDocuments/documents/MPD/ProductDocuments/DataSheets/SST39SF010A-SST39SF020A-SST39SF040-Data-Sheet-DS20005022.pdf#page=24)

For more on the P2000T, visit the [project website](https://www.philips-p2000t.nl/) or join the [Discord server](https://discord.gg/YtzJTWYAxy).
