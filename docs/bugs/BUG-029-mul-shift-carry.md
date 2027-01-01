# BUG-029: Multiplication example loses the high bit of the low byte

| Field          | Value                                                                   |
| -------------- | ----------------------------------------------------------------------- |
| Status         | Fixed                                                                   |
| Severity       | High                                                                    |
| Modules        | Example program                                                         |
| Parts and nets | [mul/mul.s](../../asm_toolchain/examples_asm/mul/mul.s), `mul_skip_add` |
| Reported       | 2027-01-01, `adfa052`                                                   |
| Related        | [BUG-030](BUG-030-mul-stack-initialization.md)                          |

## Affected components

| Component       | State        | Affected from          | Affected until         |
| --------------- | ------------ | ---------------------- | ---------------------- |
| Logisim         | Not affected |                        |                        |
| Schematics      | Not affected |                        |                        |
| PCB             | Not affected |                        |                        |
| Microcode       | Not affected |                        |                        |
| Example program | Fixed        | `4aa96d4` (2026-01-13) | `cd28bbe` (2027-01-01) |

The fault is in the example source. Logisim, the schematics, the PCB and the microcode implement the instructions used by the program.

## Description

The routine shifted the low byte `yl` and the high byte `xh` of the multiplicand independently through `ac`. The [ISA](../architecture/isa.md#alu) defines `shl` as a logical byte shift that leaves flags unchanged. The routine discarded the old bit 7 of `yl` instead of transferring it into bit 0 of `xh`.

## Impact before the fix

The returned product in `xh:ac` can be too small even when the caller has initialized the stack. The example inputs 15 and 2 give the correct result and miss the fault.

## Fix

### Example program

The loop doubles the low byte with `add ac`. The two intervening moves preserve carry. `adc ac` doubles the high byte and incorporates the bit shifted out of the low byte. Board behavior still depends on [BUG-006](BUG-006-instruction-register-clock-hazard.md).

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround for earlier versions

For the existing example, use inputs whose required multiplicand shifts stay within one byte, such as 15 and 2.

## Verification

An independent ISA interpreter executed the corrected linked example for all 65,536 input pairs. Every result in `xh:ac` matched unsigned multiplication. This verifies the program under the ISA, without hardware execution.

### Before the fix

The routine first appears in `4aa96d4` and is unchanged at `adfa052`. For `0x80` times 2, the first iteration skips the add and shifts both bytes to zero. The next iteration adds zero instead of `0x0100`. An arithmetic model of the loop with independent byte shifts disagreed with unsigned multiplication for 63,232 of 65,536 input pairs. This checks the algorithm under ISA semantics. It does not measure CPU execution.
