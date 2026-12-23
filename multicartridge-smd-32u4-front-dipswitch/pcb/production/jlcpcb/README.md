# Front DIP switch cartridge assembly

Use Gerbers.zip, BOM.csv and CPL.csv together for bottom-side assembly. B_Paste.gbp is a standalone copy of the bottom stencil layer included in the archive. KiCad 10 generated the fabrication files from the front DIP switch board. Order a 1.6 mm board with ENIG, gold fingers and a 30° bevel along J1. The 27 contacts are 2 × 8.75 mm with a 1.203 mm copper setback. Both faces have a full solder mask opening and no solder paste on J1.

The 66 placements exclude J1 (edge contacts), J3 (unpopulated ISP), SW1, SW2, Y1 and U2. Fit the switches, crystal and PLCC-32 socket separately and install the flash chip. Check the USB-C shell joints after assembly.

U2 pin 1 is tied to GND. An SST39SF040 therefore exposes its lower 256 KiB (16 banks). The current USB programmer firmware and Cartridge Studio require the SST39SF020 device ID. Use a preprogrammed SST39SF040 if fitting that part.

## Before ordering

- Review D1. The BOM assumes [SMF5.0A](https://jlcpcb.com/partdetail/C19077497) on fused USB VBUS. The original code selects a 24 V bidirectional TVS. The proposed part has 5 V standoff and a 9.2 V maximum clamp at 21.7 A. Protection of downstream devices under surge conditions has not been validated. Verify the cathode stripe faces pad 1 toward F1.
- Check pin 1, Q1 orientation and J2 opening toward the board edge in JLCPCB's preview. The CPL retains the fabrication toolkit rotations and uses the Gerber origin. For J2 (C165948), apply +1.400 mm to the raw KiCad X coordinate when regenerating. The supplied CPL already includes this correction (X −35.960 mm, Y 61.310 mm, Bottom, 90°). Verify both locating pegs and all four shell tabs in the preview before approval.
- J2 uses C165948. U12 retains UMW C2687116. The BOM corrects R16, R20 and R24–R26. KiCad sourcing fields and the original exports remain unchanged. Regenerating from KiCad alone will lose these corrections.
