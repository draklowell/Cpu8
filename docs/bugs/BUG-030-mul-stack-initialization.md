# BUG-030: Multiplication example calls a subroutine with SP at zero

| Field          | Value                                                                 |
| -------------- | --------------------------------------------------------------------- |
| Status         | Fixed                                                                 |
| Severity       | High                                                                  |
| Modules        | Example program                                                       |
| Parts and nets | [mul/main.s](../../asm_toolchain/examples_asm/mul/main.s), `call mul` |
| Reported       | 2027-01-01, `adfa052`                                                 |
| Related        | [BUG-029](BUG-029-mul-shift-carry.md)                                 |

## Affected components

| Component       | State        | Affected from          | Affected until         |
| --------------- | ------------ | ---------------------- | ---------------------- |
| Logisim         | Not affected |                        |                        |
| Schematics      | Not affected |                        |                        |
| PCB             | Not affected |                        |                        |
| Microcode       | Not affected |                        |                        |
| Example program | Fixed        | `4aa96d4` (2026-01-13) | `585b84e` (2027-01-01) |

The fault is in the example source. Logisim, the schematics, the PCB and the microcode implement the instructions used by the program.

## Description

The example loaded two operands and called `mul` before initializing `sp`. At [reset](../architecture/cpu.md#reset), `sp` is zero. The [stack](../architecture/isa.md#stack) writes the low byte of the return address at `sp` before decrementing it.

## Impact before the fix

The first stack write targets `0x0000`, the reset instruction. In writable memory it overwrites code. If ROM ignores the write, `ret` can read the original opcode as the low byte of the return address. The outcome depends on the memory implementation.

## Fix

### Example program

`main` loads `sp` with `0xFFFE` before calling `mul`. The linked image now begins with `14 FF FE` and returns to the halt at `0x000C`.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround for earlier versions

Initialize `sp` before entering the example or add a startup routine that does so.

## Verification

An independent ISA interpreter checked the linked example across all 65,536 input pairs. It observed `0C` at `0xFFFE`, `00` at `0xFFFD` and a restored `sp` after the return. Physical boards were not tested.

### Before the fix

The example first appears in `4aa96d4` and is unchanged at `adfa052`. Linking `main.s` before [mul.s](../../asm_toolchain/examples_asm/mul/mul.s) produced `04 00 3C 06 00 3D 7D 00 0A DD`. The return address is `0x0009`. With reset `sp`, the ISA implies writes of `09` at `0x0000` and `00` at `0xFFFF`. The addresses are derived from the linked bytes and stack rules. Physical memory behavior was not tested.
