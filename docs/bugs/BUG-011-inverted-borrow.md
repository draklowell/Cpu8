# BUG-011: sbb and dcb use the borrow with the wrong polarity

| Field          | Value                                                                                                                                        |
| -------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| Status         | Open                                                                                                                                         |
| Severity       | High                                                                                                                                         |
| Modules        | Microcode                                                                                                                                    |
| Parts and nets | `sbb` and `dcb` entries in `microcode/generate.py`, `~{ALUCI}`                                                                               |
| Reported       | 2026-12-30, found while comparing the microcode with Logisim                                                                                 |
| Related        | [BUG-008](BUG-008-cmp-carry-input.md), [BUG-009](BUG-009-untaken-branch-operand.md), [BUG-006](BUG-006-instruction-register-clock-hazard.md) |

## Affected components

| Component  | State        | Affected from          | Affected until |
| ---------- | ------------ | ---------------------- | -------------- |
| Logisim    | Affected     | `2f3b4f7` (2025-10-05) |                |
| Schematics | Not affected |                        |                |
| PCB        | Not affected |                        |                |
| Microcode  | Affected     | `2f3b4f7` (2025-10-05) |                |

Logisim is affected through its embedded ROM contents, which match the generated microcode at `2f3b4f7` and `e0c78b1`. The boards are affected only through the programmed ROMs. The emulator uses the conventional borrow.

`dcb` has had this error since `2f3b4f7`. `sbb` has had it since `e0c78b1` (2025-12-07). Before that commit `sbb` selected function 0xF, which ignores the second operand, so it was wrong in a different way.

## Description

The 74LS181 subtracts by adding the complement. After `sub`, `dec`, `sbb` or `dcb`, C = 1 means that no borrow occurred. The next byte must be computed as:

```text
sbb: A - B - 1 + C
dcb: A - 1 + C
```

Both instructions use `CarryMode.INVERTED`, which feeds the opposite of C into the ALU. They compute A - B - C and A - C. One is subtracted exactly when no borrow occurred.

## Impact

- This affects `sbb` with every register and `sbbi` (0xAF to 0xB5), and `dcb` (0xC8 to 0xCD).
- The high byte of every 16-bit subtraction or decrement is wrong by one, up or down. The low byte is correct.
- Flags of the high byte are wrong as well, so signed and unsigned 16-bit comparisons fail.
- `adc` and `icc` use the correct polarity. The failure is constant.

On the boards, BUG-006 can change the carry input again during the same instruction.

## Fix

### Logisim

Not fixed. Load the ROM contents generated from the corrected microcode. Invert bits 3 and 4 of image 2 first, see [datapath-control.md](../architecture/datapath-control.md#control-store).

### Schematics

Not required.

### PCB

Not required.

### Microcode

Not fixed. Proposal: change `CarryMode.INVERTED` to `CarryMode.TRANSPARENT` in the `sbb` and `dcb` entries. Then run `make microcode` and reprogram the ROMs.

`e0c78b1` introduced `INVERTED` for `sbb` explicitly. If the authors want C = 1 to mean borrow, `sub`, `dec` and `cmp` would have to produce that flag instead. This needs a different carry circuit and is not proposed here.

### Physical board rework

Not recorded. Only the microcode ROMs need reprogramming.

## Workaround

Subtract the high bytes with `sub` and apply `dec` to the high byte if the low byte produced a borrow. With ROMs programmed before `4e8bee4`, test for the borrow with `jcx` or `jncx`, because of BUG-009.

## Verification

- All opcodes were compared between Logisim and a model of the microcode in every clock.
- Program `11 01 00 BC C9 DD` (`ldi-x 0x0100`, `dec-ac`, `dcb-xh`, `hlt`) gives X = 0x01FF. The expected value is 0x00FF. With 0x0102 the result is 0x0001 instead of 0x0101.
- X - Y was computed with `sub-yl` and `sbb-yh` for 676 operand pairs in the model. All 676 results are wrong with the current microcode and correct with the proposal in a scratch copy of the generator.
- The proposal was not run in Logisim or on a board. The netlist simulator cannot confirm subtraction because its 74LS181 model has the wrong carry polarity.
