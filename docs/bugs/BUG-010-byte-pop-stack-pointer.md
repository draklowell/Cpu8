# BUG-010: Byte pop moves the stack pointer by two

| Field          | Value                                                                      |
| -------------- | -------------------------------------------------------------------------- |
| Status         | Open                                                                       |
| Severity       | High                                                                       |
| Modules        | Microcode                                                                  |
| Parts and nets | `Pop` in `microcode/generate.py`, stack pointer increment (image 2, bit 7) |
| Reported       | 2026-12-30, found while comparing the microcode with Logisim               |
| Related        | None                                                                       |

## Affected components

| Component  | State        | Affected from          | Affected until |
| ---------- | ------------ | ---------------------- | -------------- |
| Logisim    | Affected     | `2f3b4f7` (2025-10-05) |                |
| Schematics | Not affected |                        |                |
| PCB        | Not affected |                        |                |
| Microcode  | Affected     | `2f3b4f7` (2025-10-05) |                |

Logisim is affected through its embedded ROM contents. They match the microcode generated at `2f3b4f7` and `e0c78b1`. The boards are affected only through the programmed ROMs. The emulator moves `SP` by one for a byte `pop`.

The microcode of `84c7ac7` incremented `SP` once per byte. The error appeared when `2f3b4f7` rebuilt the stack routines for a single bus.

## Description

`SP` points to the next free byte. A byte `push` writes at `SP` and decrements it once. A byte `pop` must therefore increment `SP` once and read.

The `Pop` routine has four steps:

| Step | Action                                    |
| ---- | ----------------------------------------- |
| 1    | `SP` + 1                                  |
| 2, 3 | Address register from `SP`                |
| 4    | Target from memory, `SP` + 1, address + 1 |

The increments in step 4 are needed by `PopWord`, which calls `Pop` for the high byte and then reads the low byte. A byte `pop` stops after step 4, so `SP` ends one too high.

## Impact

- This affects `pop-ac`, `pop-xh`, `pop-yl`, `pop-yh`, `pop-fr`, `pop-zl` and `pop-zh` (opcodes 0x5F to 0x65). The popped value is correct.
- After one `push` and `pop` pair, `SP` is one higher than before. Every further pair adds one.
- The next `pop` or `ret` reads from the wrong address. A subroutine that saves a register with `push` and `pop` returns to a wrong address.
- `pop-x`, `pop-y`, `pop-z` and all returns are correct. The failure is constant.

## Fix

### Logisim

Not fixed. Load the ROM contents generated from the corrected microcode. Invert bits 3 and 4 of image 2 first, see [datapath-control.md](../../.artifacts/architecture/datapath-control.md#control-store).

### Schematics

Not required.

### PCB

Not required.

### Microcode

Not fixed. Proposal: remove both increments from the last step of `Pop` and give `PopWord` its own first read step that keeps them. Then run `make microcode` and reprogram the ROMs.

### Physical board rework

Not recorded. Only the microcode ROMs need reprogramming.

## Workaround

Push and pop register pairs only, for example `push-x` and `pop-x`. Alternatively, execute two byte pushes for every byte `pop`.

## Verification

- Logisim circuit `CPU` was compared with a model of the microcode in every clock for all 222 opcodes. Both add two to `SP`. The netlist simulator gives the same result.
- Program `14 FF FE 54 5F DD` (`ldi-sp 0xFFFE`, `push-ac`, `pop-ac`, `hlt`) ends with `SP` = 0xFFFF. The expected value is 0xFFFE.
- The proposal gives 0xFFFE in the microcode model with a scratch copy of the generator. It was not run in Logisim or on a board.
- No document states the intended behaviour. The symmetry with `push`, the older microcode and the emulator support the expected value.
