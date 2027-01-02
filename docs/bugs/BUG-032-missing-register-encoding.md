# BUG-032: Unsupported register combinations emit opcode zero

| Field          | Value                                                                                                                                                                    |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Status         | Fixed                                                                                                                                                                    |
| Severity       | High                                                                                                                                                                     |
| Modules        | Assembler                                                                                                                                                                |
| Parts and nets | [InstrEncoding.hpp](../../asm_toolchain/src/asm/InstrEncoding.hpp), `Key` and [InstrEncoding.cpp](../../asm_toolchain/src/asm/InstrEncoding.cpp), `EncodeTable::resolve` |
| Reported       | 2027-01-01, `adfa052`                                                                                                                                                    |
| Related        | [BUG-031](BUG-031-immediate-width.md)                                                                                                                                    |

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

[Pass1.cpp](../../asm_toolchain/src/asm/Pass1.cpp) accepted a signature without verifying the actual register combination. The lookup arrays were zero-initialized. `pickOpcode` returned zero for missing entries, and the emitter still wrote the operand bytes.

## Impact before the fix

Opcode `00` executes `nop`. Any remaining bytes become instructions. In [Example.S](../../asm_toolchain/examples_asm/Example.S), `ld z, [n]` links to `00 40 00` at offset `0x12`. The CPU executes `nop`, `mov xh, fr` and `nop`. The linker correctly resolved `n` to `0x4000`.

## Fix

### Assembler

[EncodeTable::resolve](../../asm_toolchain/src/asm/InstrEncoding.cpp) matches the mnemonic, operand types and register identities in both passes. Missing entries fail during sizing. `nop` retains opcode zero. The examples use supported register names and widths.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround for earlier versions

Use only combinations listed in the [ISA](../architecture/isa.md). Use `ldi z, n` to load an address. To load a byte from memory, specify a byte register such as `zl`.

## Verification

After the fix, all 63 supported forms below produced the expected bytes and all 117 missing forms failed during assembly. The corrected `ld zl, [n]` in `Example.S` emits `0E 40 00`.

### Before the fix

Reproduced with builds of `9c87bbc` and `adfa052`. `9c87bbc` is the earliest revision tested for this report. The introducing commit was not traced.

`ld x, [0x1234]` emitted `00 12 34`. At `adfa052`, all combinations below were checked with the 12 register names. Every unsupported form in the table assembled with opcode zero. The symbolic `ldi` cases were linked with `target` at address 3.

| Form             | Correct | Unsupported forms accepted | Example          | Output     |
| ---------------- | ------- | -------------------------- | ---------------- | ---------- |
| `mov dst, src`   | 45      | 99                         | `mov ac, sp`     | `00`       |
| `ld r, [0x1234]` | 7       | 5                          | `ld x, [0x1234]` | `00 12 34` |
| `st [0x1234], r` | 7       | 5                          | `st [0x1234], x` | `00 12 34` |
| `ldi r, target`  | 4       | 8                          | `ldi zl, target` | `00 00 03` |

See the [example ROM dump](../asm-toolchain.md#verification-and-reproduction).
