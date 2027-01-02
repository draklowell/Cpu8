# BUG-049: Large data relocation offsets wrap to zero

| Field          | Value                                                                                  |
| -------------- | -------------------------------------------------------------------------------------- |
| Status         | Fixed                                                                                  |
| Severity       | High                                                                                   |
| Modules        | Assembler                                                                              |
| Parts and nets | [Directives.cpp](../../asm_toolchain/src/Directives.cpp), `Directives::emitPass2`      |
| Reported       | 2027-01-02, `8cb83e1`                                                                  |
| Related        | [BUG-050](BUG-050-relocation-input-bounds.md), [BUG-051](BUG-051-rom-address-limit.md) |

## Affected components

| Component  | State        | Affected from                     | Affected until         |
| ---------- | ------------ | --------------------------------- | ---------------------- |
| Logisim    | Not affected |                                   |                        |
| Schematics | Not affected |                                   |                        |
| PCB        | Not affected |                                   |                        |
| Microcode  | Not affected |                                   |                        |
| Assembler  | Fixed        | Present at `adfa052` (2026-12-30) | `61e4687` (2027-01-02) |

The fault occurs in the host toolchain before execution. The CPU models, boards and microcode do not perform this operation.

## Description

The `.word` emitter narrows the section offset to `uint16_t` before building the relocation. [Pass2.cpp](../../asm_toolchain/src/Pass2.cpp) checks the same limit for `.text`, but `.rodata` and `.data` retain the narrowed value.

## Impact

A relocation at byte 65,536 patches the first word of the section. The intended word remains zero. The object itself contains the wrong offset even if a later link rejects its size.

## Fix

### Assembler

The assembler checks each symbolic data word's section-relative offset before narrowing it to 16 bits. The check covers `.data` and `.rodata` as well as `.text`.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround for earlier versions

Keep symbolic words within the representable range and inspect the relocation offsets with `cpu_objdump`.

## Verification

Tests accept a representable symbolic word offset and reject offset 65,536 in all three emitting sections.

### Before the fix

Define `main` at a `nop` and `label` at the next `hlt`. In `.rodata`, emit 65,536 copies of byte `0x41` followed by `.word label`. `cpu_objdump` showed an `ABS16` relocation at offset 0. Linking with `--rom-size 0` produced `00 DD 00 01 41` at the start and `00 00` at the end. With 65,535 prefix bytes the offset was 65,535. At offset 65,536 in `.text`, the assembler rejected the relocation.

Reproduced at `8cb83e1` and `adfa052`. The introducing commit was not traced.
