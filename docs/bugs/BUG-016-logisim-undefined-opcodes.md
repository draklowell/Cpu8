# BUG-016: Undefined opcodes corrupt the flag register in Logisim

| Field          | Value                                                                  |
| -------------- | ---------------------------------------------------------------------- |
| Status         | Fixed                                                                  |
| Severity       | Low                                                                    |
| Modules        | Logisim circuit `InstructionDecoder`, Microcode                        |
| Parts and nets | Four control store ROMs, flag update (image 0, bit 4)                  |
| Reported       | 2026-12-30, found while testing interrupts with random memory contents |
| Related        | None                                                                   |

## Affected components

| Component  | State        | Affected from          | Affected until         |
| ---------- | ------------ | ---------------------- | ---------------------- |
| Logisim    | Fixed        | `e0c78b1` (2025-12-07) | `d373582` (2026-12-30) |
| Schematics | Not affected |                        |                        |
| PCB        | Not affected |                        |                        |
| Microcode  | Fixed        | `e0c78b1` (2025-12-07) | `890f3f4` (2026-01-11) |

`e0c78b1` is the earliest revision checked for this effect. Older revisions also fill unused addresses with 0, but use another control word layout. Boards are affected only if their ROMs were programmed with images generated before `890f3f4`. The images on the real boards are unknown.

## Description

Opcodes 0xDE to 0xFF have no microcode. The current generator fills their addresses with the control word of `hlt`. The ROM contents in Logisim were generated before that change and contained 0. A zero word also halts, but its active-low flag update bit is 0 as well. `FR` then loaded the ALU outputs, which float because the ALU is not selected. The flags are part of the ROM address, so all control outputs became undefined after that clock.

## Impact

With the old ROM contents:

- After an undefined opcode, `FR` bits 5 to 7, `NotHalt`, `MR`, `MW` and `IntAck` are undefined in Logisim. Only reset restores a defined state. No defined program is affected.
- This can mislead debugging and comparisons with other models.

An earlier version of this report stated that the CPU halts in both cases and only the flags are wrong. That is true only until the next clock.

## Fix

### Logisim

Fixed in `d373582`. The 44,464 unused addresses in the four ROMs of `InstructionDecoder` contain the control word of `hlt`. These are all steps of the opcodes 0xDE to 0xFF and the steps that defined opcodes never reach.

| ROM location | Image      | Old  | New  |
| ------------ | ---------- | ---- | ---- |
| (510,360)    | `rom0.bin` | 0x00 | 0x30 |
| (520,600)    | `rom1.bin` | 0x00 | 0x80 |
| (520,840)    | `rom2.bin` | 0x00 | 0x00 |
| (530,1080)   | `rom3.bin` | 0x00 | 0x03 |

The word of `rom2.bin` is 0x18 in the generated image and 0x00 in Logisim, because bits 3 and 4 are inverted there. All four ROMs now equal the generated images after this conversion, see [datapath-control.md](../architecture/datapath-control.md#control-store).

### Schematics

Not required.

### PCB

Not required.

### Microcode

Fixed in `890f3f4`. Unused addresses contain the `hlt` control word.

### Physical board rework

Not recorded. Program the ROMs with images generated at `890f3f4` or later.

## Workaround

With the old ROM contents, do not execute opcodes above 0xDD.

## Verification

- The ROM contents of `main.circ` at `776c4e7` equal the images generated at `e0c78b1` in all 262,144 bytes. The fixes of BUG-008 to BUG-012 changed only defined opcodes, so they did not fix this bug.
- Logisim 4.0.0 ran each of the 34 undefined opcodes from four random states. Before the fix, `FR` and the control outputs were undefined for all 34. After the fix, the CPU halts and keeps `FR`.
- After the fix, the 222 defined opcodes still match the microcode model in every clock. The known contention of BUG-015 was excluded.
- `tests/test_logisim_microcode.py` compares all four ROMs of `main.circ` with the generated images. It fails without the fix.
- At opcode 0xDE the images contain 00 00 00 00 at `e0c78b1` and 30 80 18 03 at `969ca3d`. The second value is the control word of `hlt`.
- The effect on boards with old images was not evaluated.
