# BUG-016: Undefined opcodes corrupt the flag register in Logisim

| Field          | Value                                                                  |
| -------------- | ---------------------------------------------------------------------- |
| Status         | Open                                                                   |
| Severity       | Low                                                                    |
| Modules        | Logisim circuit `InstructionDecoder`, Microcode                        |
| Parts and nets | Four control store ROMs, flag update (image 0, bit 4)                  |
| Reported       | 2026-12-30, found while testing interrupts with random memory contents |
| Related        | None                                                                   |

## Affected components

| Component  | State        | Affected from          | Affected until         |
| ---------- | ------------ | ---------------------- | ---------------------- |
| Logisim    | Affected     | `e0c78b1` (2025-12-07) |                        |
| Schematics | Not affected |                        |                        |
| PCB        | Not affected |                        |                        |
| Microcode  | Fixed        | `e0c78b1` (2025-12-07) | `890f3f4` (2026-01-11) |

`e0c78b1` is the earliest revision checked for this effect. Older revisions also fill unused addresses with 0, but use another control word layout. Boards are affected only if their ROMs were programmed with images generated before `890f3f4`. The images on the real boards are unknown.

## Description

Opcodes 0xDE to 0xFF have no microcode. The current generator fills their addresses with the control word of `hlt`. The ROM contents in Logisim were generated before that change and contain 0. A zero word also halts, but its active-low flag update bit is 0 as well. `FR` then loads the ALU outputs, which float because the ALU is not selected.

## Impact

- The CPU halts in both cases and leaves the halt state only through reset, which clears `FR` in Logisim. No defined program is affected.
- The flags shown after an undefined opcode are wrong. This can mislead debugging and comparisons with other models.

## Fix

### Logisim

Not fixed. Load the ROM contents from the current generator. Invert bits 3 and 4 of image 2 first, see [datapath-control.md](../../.artifacts/architecture/datapath-control.md#control-store). Any ROM update for another microcode bug also fixes this one.

### Schematics

Not required.

### PCB

Not required.

### Microcode

Fixed in `890f3f4`. Unused addresses contain the `hlt` control word.

### Physical board rework

Not recorded. Program the ROMs with images generated at `890f3f4` or later.

## Workaround

Do not execute opcodes above 0xDD.

## Verification

- The ROM contents of `main.circ` at `776c4e7` equal the images generated at `e0c78b1` in all 262,144 bytes. `db00d5d` changed only 112 words of defined opcodes (BUG-008), so this bug remains.
- With complete images from the generator at `db00d5d`, converted as described above, a scratch copy of `main.circ` halts on opcodes 0xDE to 0xFF without changing `FR`. Opcodes 0xC8 to 0xDD also matched the microcode model.
- At opcode 0xDE the images contain 00 00 00 00 at `e0c78b1` and 30 80 18 03 at `969ca3d`. The second value is the control word of `hlt`.
- `FR` corruption after an undefined opcode was observed in Logisim 4.0.0. The effect on boards with old images was not evaluated.
