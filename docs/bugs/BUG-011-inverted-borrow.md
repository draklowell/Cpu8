# BUG-011: sbb and dcb use the borrow with the wrong polarity

| Field          | Value                                                                                                                                        |
| -------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| Status         | Fixed                                                                                                                                        |
| Severity       | High                                                                                                                                         |
| Modules        | Microcode                                                                                                                                    |
| Parts and nets | `sbb` and `dcb` entries in `microcode/generate.py`, `~{ALUCI}`                                                                               |
| Reported       | 2026-12-30, found while comparing the microcode with Logisim                                                                                 |
| Related        | [BUG-008](BUG-008-cmp-carry-input.md), [BUG-009](BUG-009-untaken-branch-operand.md), [BUG-006](BUG-006-instruction-register-clock-hazard.md) |

## Affected components

| Component  | State        | Affected from          | Affected until         |
| ---------- | ------------ | ---------------------- | ---------------------- |
| Logisim    | Fixed        | `2f3b4f7` (2025-10-05) | `fa98859` (2026-12-30) |
| Schematics | Not affected |                        |                        |
| PCB        | Not affected |                        |                        |
| Microcode  | Fixed        | `2f3b4f7` (2025-10-05) | `fa98859` (2026-12-30) |

Logisim was affected through its embedded ROM contents, which matched the generated microcode at `2f3b4f7` and `e0c78b1`. The boards are affected only through the programmed ROMs. ROMs programmed from microcode before `fa98859` still contain the bug. The emulator uses the conventional borrow.

`dcb` had this error since `2f3b4f7`. `sbb` had it since `e0c78b1` (2025-12-07). Before that commit `sbb` selected function 0xF, which ignores the second operand, so it was wrong in a different way.

## Description

The 74LS181 subtracts by adding the complement. After `sub`, `dec`, `sbb` or `dcb`, C = 1 means that no borrow occurred. The next byte must be computed as:

```text
sbb: A - B - 1 + C
dcb: A - 1 + C
```

Both instructions used `CarryMode.INVERTED`, which fed the opposite of C into the ALU. They computed A - B - C and A - C. One was subtracted exactly when no borrow occurred.

## Impact

With the old microcode:

- This affects `sbb` with every register and `sbbi` (0xAF to 0xB5), and `dcb` (0xC8 to 0xCD).
- The high byte of every 16-bit subtraction or decrement is wrong by one, up or down. The low byte is correct.
- Flags of the high byte are wrong as well, so signed and unsigned 16-bit comparisons fail.
- `adc` and `icc` use the correct polarity. The failure is constant.

On the boards, BUG-006 can change the carry input again during the same instruction.

## Fix

### Logisim

Fixed in `fa98859`. In the ROM at (510,360) of `InstructionDecoder`, which holds `rom0.bin`, bit 5 was inverted in 208 words. This is the active-low `~{ALUCI}`. The words are the ALU steps of the 13 instructions in all 16 flag and interrupt contexts, counted from 0:

| Instructions          | Opcodes      | Step |
| --------------------- | ------------ | ---- |
| `sbb` with a register | 0xAF to 0xB4 | 2    |
| `sbbi`                | 0xB5         | 4    |
| `dcb`                 | 0xC8 to 0xCD | 1    |

All other words are unchanged.

### Schematics

Not required.

### PCB

Not required.

### Microcode

Fixed in `fa98859`. The `sbb` and `dcb` entries use `CarryMode.TRANSPARENT`. `CarryMode.INVERTED` had no other use and was removed. The generated images differ from the previous ones only in the same 208 words of `rom0.bin`. Cycle counts did not change.

`e0c78b1` introduced `INVERTED` for `sbb` explicitly. The fix keeps the meaning of C that `sub`, `dec` and `cmp` already produce. C = 1 as a borrow would need a different carry circuit.

### Physical board rework

Not recorded. Run `make microcode` and reprogram the ROMs that hold `rom0.bin`, which is also written as the halves `table0.bin` and `table1.bin`. Both halves changed. No wiring changes are needed.

## Workaround

With the old ROM contents, subtract the high bytes with `sub` and apply `dec` to the high byte if the low byte produced a borrow. With ROMs programmed before `4e8bee4`, test for the borrow with `jcx` or `jncx`, because of BUG-009.

## Verification

- Before and after the fix, all 222 opcodes matched a model of the microcode in Logisim 4.0.0 in every clock, with two random states per opcode after the fix. The known contention of BUG-015 was excluded.
- Program `11 01 00 BC C9 DD` (`ldi-x 0x0100`, `dec-ac`, `dcb-xh`, `hlt`) gave X = 0x01FF in Logisim before the fix and gives the correct 0x00FF after it. With 0x0102 the result was 0x0001 and is now 0x0101.
- X - Y was computed with `sub-yl` and `sbb-yh` for 676 operand pairs in the model. All 676 results were wrong with the old microcode. After the fix, 324 pairs of boundary values give the correct result and carry in the model, and eight of them were also run in Logisim. All eight were wrong there before the fix.
- `tests/test_borrow_microcode.py` checks the generated control words of all 13 instructions against the 74LS181 subtract and decrement functions for all operands and both states of C. It fails without the fix.
- The emulator already used this borrow and was not changed.
- The netlist simulator cannot confirm subtraction because its 74LS181 model has the wrong carry polarity. No board was tested.
