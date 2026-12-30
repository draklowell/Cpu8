# BUG-008: Compare instructions subtract one too much

| Field          | Value                                              |
| -------------- | -------------------------------------------------- |
| Status         | Open                                               |
| Severity       | High                                               |
| Modules        | Microcode                                          |
| Parts and nets | `cmp` entry in `microcode/generate.py`, `~{ALUCI}` |
| Reported       | 2026-12-30, found while verifying BUG-001          |
| Related        | [BUG-001](BUG-001-zero-flag-detection.md)          |

## Affected components

| Component  | State        | Affected from          | Affected until |
| ---------- | ------------ | ---------------------- | -------------- |
| Logisim    | Affected     | `2f3b4f7` (2025-10-05) |                |
| Schematics | Not affected |                        |                |
| PCB        | Not affected |                        |                |
| Microcode  | Affected     | `2f3b4f7` (2025-10-05) |                |

Logisim is affected through its embedded ROM contents. They match the microcode generated at `2f3b4f7` and, after the update in `e0c78b1`, at `e0c78b1`. The boards are affected only through the programmed ROMs.

## Description

`cmp` uses the 74LS181 subtract function (S = 0x6, M = 0) with `CarryMode.ALWAYS_ZERO`. Without a carry input this function computes A - B - 1. `sub` had the same error until `e0c78b1`, where it changed to `CarryMode.ALWAYS_ONE`. `cmp` was not changed.

The emulator computes A - B for `cmp`.

## Impact

This affects `cmp` with every register and `cmpi`:

- Equal operands give 0xFF, so Z is 0. Z is 1 only when A equals B + 1, even with a correct zero detector.
- Carry is set when A > B instead of A >= B, so equality takes the wrong branch.
- Sign is taken from A - B - 1. Equal operands give a negative result.

On the boards, BUG-001 further changes the zero flag.

## Fix

### Logisim

Not fixed. Load the ROM contents generated from the corrected microcode.

### Schematics

Not required.

### PCB

Not required.

### Microcode

Not fixed. Proposal: change `CarryMode.ALWAYS_ZERO` to `CarryMode.ALWAYS_ONE` in the `cmp` entry, run `make microcode` and reprogram the ROMs.

### Physical board rework

Not recorded. Only the microcode ROMs need reprogramming.

## Workaround

Use `subi` or `sub` when the accumulator value is no longer needed. For the zero flag, BUG-001 must also be fixed.

## Verification

- All operand pairs were evaluated with the 74LS181 subtract function.
- Logisim ROM contents were compared byte by byte with the microcode generated at `2f3b4f7` and `e0c78b1`.
- The simulator cannot confirm this bug. Its 74LS181 model passes the wrong carry between slices during subtraction, so 5 compared with 5 gives 0x0F instead of 0xFF.
