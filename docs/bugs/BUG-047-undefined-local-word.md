# BUG-047: An undefined local word can bind to another object

| Field          | Value                                                                                                                                                |
| -------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| Status         | Open                                                                                                                                                 |
| Severity       | High                                                                                                                                                 |
| Modules        | Assembler and linker                                                                                                                                 |
| Parts and nets | [RelocResolver.cpp](../../asm_toolchain/src/RelocResolver.cpp), `resolveSymbolForReloc` and [Directives.cpp](../../asm_toolchain/src/Directives.cpp) |
| Reported       | 2027-01-02, `8cb83e1`                                                                                                                                |
| Related        | [BUG-048](BUG-048-weak-symbol-override.md)                                                                                                           |

## Affected components

| Component  | State        | Affected from                     | Affected until |
| ---------- | ------------ | --------------------------------- | -------------- |
| Logisim    | Not affected |                                   |                |
| Schematics | Not affected |                                   |                |
| PCB        | Not affected |                                   |                |
| Microcode  | Not affected |                                   |                |
| Assembler  | Affected     | Present at `adfa052` (2026-12-30) |                |
| Linker     | Affected     | Present at `adfa052` (2026-12-30) |                |

The fault occurs in the host toolchain before execution. The CPU models, boards and microcode do not perform this operation.

## Description

Symbolic `.word` values in `.rodata` can produce an undefined local symbol. The resolver searches the global table by name whenever the section index is negative, without checking the binding. The [object format guide](../../asm_toolchain/docs/DOCUMENTATION.md) limits local symbols to one object.

## Impact

A misspelled local reference can silently point at an unrelated export. The same reference in `.text` fails assembly.

## Fix

### Assembler and linker

Proposed, not implemented. Reject undefined local words in the assembler after collecting declarations. Also reject undefined local relocations in the linker before consulting the global table.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround

Declare external references with `.extern` and verify that every local reference has a definition in the same object.

## Verification

Assemble the two sources below separately with `cpua --no-preprocess --object`. `cpu_objdump` reports `target` in the first object as `LOCAL` with section `-1`. Linking in this order with `--rom-size 0` succeeds and emits `DD 00 00 01`. Adding `.extern target` produces the same bytes with the correct global binding. Changing `.rodata` to `.text` without `.extern` reports an undefined symbol.

```asm
.global main
main:
hlt
.rodata
.word target
```

```asm
.global target
target:
nop
```

Reproduced at `8cb83e1` and `adfa052`. The introducing commit was not traced.
