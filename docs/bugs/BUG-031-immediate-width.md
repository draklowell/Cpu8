# BUG-031: Small constants select the wrong operand width

| Field          | Value                                                                                               |
| -------------- | --------------------------------------------------------------------------------------------------- |
| Status         | Fixed                                                                                               |
| Severity       | High                                                                                                |
| Modules        | Assembler                                                                                           |
| Parts and nets | [Parser.cpp](../../asm_toolchain/src/asm/Parser.cpp), `parseArgument` and `adjustImmediateArgument` |
| Reported       | 2027-01-01, `adfa052`                                                                               |
| Related        | [BUG-032](BUG-032-missing-register-encoding.md)                                                     |

## Affected components

| Component  | State        | Affected from                     | Affected until         |
| ---------- | ------------ | --------------------------------- | ---------------------- |
| Logisim    | Not affected |                                   |                        |
| Schematics | Not affected |                                   |                        |
| PCB        | Not affected |                                   |                        |
| Microcode  | Not affected |                                   |                        |
| Assembler  | Fixed        | Present at `9c87bbc` (2025-10-27) | `392214d` (2027-01-01) |

The fault occurs during assembly. Logisim, the schematics, the PCB and the microcode do not perform this step.

## Description

`parseArgument` classified every literal below 256 as `Imm8`. `adjustImmediateArgument` returned early for that type, even when the destination or instruction required `Imm16`. Both passes sized `ldi z, 0x00DD` as two bytes. The missing byte encoding for `z` then produced opcode zero through BUG-032.

## Impact before the fix

`ldi` into `x`, `y`, `z` or `sp` emits `00` and the low byte. The CPU executes that byte as an opcode. `ldi z, 0x00DD` becomes `nop` and `hlt` instead of `13 00 DD`. All direct jump and call forms reject numeric targets from `0x0000` through `0x00FF`. Leading zeroes do not help.

## Fix

### Assembler

The parser starts numeric operands at word width. It narrows a value only when the encoding table contains a byte form for the mnemonic and destination. A value that exceeds the byte range now fails before emission.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround for earlier versions

Use a label and link with `cpua --object` and `cpul` for addresses. For a small constant, load the two halves of a register pair separately. `mov sp, z` can then copy a prepared word to `sp` if `z` is available.

## Verification

After the fix, all 4,608 low-value combinations matched their three expected bytes in both uppercase and lowercase. The regression suite also checks `0x0100` and `0xFFFF`.

### Before the fix

Reproduced with builds of `9c87bbc` and `adfa052`. `9c87bbc` is the earliest revision tested for this report. The introducing commit was not traced.

`ldi z, 0x00DD` emitted `00 DD`, and `jmp 0x00FF` failed with invalid operands. At `adfa052`, all 1,024 combinations of four word destinations and 256 low literals miscompiled. All 3,584 combinations of 14 direct jumps and calls and 256 low targets failed. A label at address 6 linked correctly as `13 00 06 75 00 06 DD` for a load, jump and halt. See the [reproduction commands](../asm-toolchain.md#verification-and-reproduction).
