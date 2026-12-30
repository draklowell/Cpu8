# BUG-008: Compare instructions subtract one too much

| Field          | Value                                              |
| -------------- | -------------------------------------------------- |
| Status         | Fixed                                              |
| Severity       | High                                               |
| Modules        | Microcode                                          |
| Parts and nets | `cmp` entry in `microcode/generate.py`, `~{ALUCI}` |
| Reported       | 2026-12-30, found while verifying BUG-001          |
| Related        | [BUG-001](BUG-001-zero-flag-detection.md)          |

## Affected components

| Component  | State        | Affected from          | Affected until         |
| ---------- | ------------ | ---------------------- | ---------------------- |
| Logisim    | Fixed        | `2f3b4f7` (2025-10-05) | `db00d5d` (2026-12-30) |
| Schematics | Not affected |                        |                        |
| PCB        | Not affected |                        |                        |
| Microcode  | Fixed        | `2f3b4f7` (2025-10-05) | `db00d5d` (2026-12-30) |

Logisim was affected through its embedded ROM contents. They matched the microcode generated at `2f3b4f7` and, after the update in `e0c78b1`, at `e0c78b1`. The boards are affected only through the programmed ROMs. ROMs programmed from microcode before `db00d5d` still contain the bug.

## Description

`cmp` used the 74LS181 subtract function (S = 0x6, M = 0) with `CarryMode.ALWAYS_ZERO`. Without a carry input this function computes A - B - 1. `sub` had the same error until `e0c78b1`, where it changed to `CarryMode.ALWAYS_ONE`. `cmp` was not changed until `db00d5d`.

The emulator computes A - B for `cmp`, but its handlers for 0xD5 to 0xD9 compare the wrong register. That is a separate emulator fault, see [software-models.md](../software-models.md).

## Impact

With the old microcode, this affects `cmp` with every register and `cmpi`:

- Equal operands give 0xFF, so Z is 0. Z is 1 only when A equals B + 1, even with a correct zero detector.
- Carry is set when A > B instead of A >= B, so equality takes the wrong branch.
- Sign is taken from A - B - 1. Equal operands give a negative result.

On the boards, BUG-001 further changes the zero flag.

## Fix

### Logisim

Fixed in `db00d5d`. In the ROM at (510,360) of `InstructionDecoder`, which holds `rom0.bin`, 112 words changed from 0x20 to 0x00. This clears bit 5, the active-low `~{ALUCI}`. The words are the ALU steps of the seven compare instructions in all 16 flag and interrupt contexts:

| Instructions          | Opcodes      | Step |
| --------------------- | ------------ | ---- |
| `cmp` with a register | 0xD4 to 0xD9 | 2    |
| `cmpi`                | 0xDA         | 4    |

Only these words were patched. The rest of the four ROMs still matches the microcode at `e0c78b1`. Do not load a complete image from the current generator without conversion. It also inverts bit 4 of the `FromDBus` and `ToDBus` selects, which are bits 3 and 4 of `rom2.bin`, and fills unused words with a halt. After inverting these two bits, a complete image can be loaded, see [datapath-control.md](../architecture/datapath-control.md#control-store). The halt words are harmless and fix BUG-016.

### Schematics

Not required.

### PCB

Not required.

### Microcode

Fixed in `db00d5d`. The `cmp` entry uses `CarryMode.ALWAYS_ONE`. The generated images differ from the previous ones only in the same 112 words of `rom0.bin`.

### Physical board rework

Not recorded. Run `make microcode` and reprogram the ROMs that hold `rom0.bin`, which is also written as the halves `table0.bin` and `table1.bin`. Both halves changed. No wiring changes are needed.

## Workaround

With the old ROM contents, use `subi` or `sub` when the accumulator value is no longer needed. For the zero flag, BUG-001 must also be fixed.

## Verification

- All 65536 operand pairs were evaluated with a gate-level model of two cascaded 74LS181 chips and the control words from the ROMs. Before the fix, the result was wrong for every pair, carry for 256 pairs, sign for 512 and zero for 512. After the fix, all four are correct for every pair.
- Logisim ROM contents were compared byte by byte with the microcode generated at `2f3b4f7` and `e0c78b1`. After the fix they match the microcode at `e0c78b1` with only the `cmp` carry mode changed.
- `tests/test_compare_microcode.py` checks the generated control words. It fails without the fix.
- The corrected `main.circ` was run in Logisim 4.0.0 on 2026-12-30 after merging `db00d5d`. All 222 opcodes matched a model of the current microcode in every clock, with two random states per opcode. The known contention of BUG-015 was excluded.
- In the same model, `AC` = 5 and `cmpi 5` (`03 05 DA 05 DD`) give `FR` = 0x80, so Z = 1. Before the fix this gave 0x60. `cmpi 4` now gives 0x00 and `cmpi 6` gives 0x60.
- `asm_toolchain/examples_asm/mul/mul.s` uses `cmpi 0` and `jz` as an equality test. In the microcode model, 15 times 2 returned 0x03F1 before the fix and returns 0x001E after it.
- No board was tested.
- The simulator could not confirm this bug, because its 74LS181 model passed the wrong carry between slices during subtraction. The model was corrected with the verification suite, whose `cmp` tests pass on all three designs.
