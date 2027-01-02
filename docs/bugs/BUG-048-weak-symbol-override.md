# BUG-048: A strong definition cannot override a weak symbol

| Field          | Value                                                                                              |
| -------------- | -------------------------------------------------------------------------------------------------- |
| Status         | Open                                                                                               |
| Severity       | Medium                                                                                             |
| Modules        | Linker                                                                                             |
| Parts and nets | [RelocResolver.cpp](../../asm_toolchain/src/RelocResolver.cpp), `RelocResolver::buildGlobalSymtab` |
| Reported       | 2027-01-02, `8cb83e1`                                                                              |
| Related        | [BUG-047](BUG-047-undefined-local-word.md)                                                         |

## Affected components

| Component  | State        | Affected from                     | Affected until |
| ---------- | ------------ | --------------------------------- | -------------- |
| Logisim    | Not affected |                                   |                |
| Schematics | Not affected |                                   |                |
| PCB        | Not affected |                                   |                |
| Microcode  | Not affected |                                   |                |
| Linker     | Affected     | Present at `adfa052` (2026-12-30) |                |

The fault occurs in the host toolchain before execution. The CPU models, boards and microcode do not perform this operation.

## Description

The [object format](../../asm_toolchain/include/ObjectFormat.hpp) distinguishes local, global and weak bindings. The [guide](../../asm_toolchain/docs/DOCUMENTATION.md) allows stronger definitions to override weak ones. The linker treats both nonlocal bindings as strong.

## Impact

Objects using the C++ API to provide a weak default cannot be linked with a strong replacement. The assembly syntax does not expose a `.weak` directive.

## Fix

### Linker

Proposed, not implemented. Track the winning binding per name. Prefer a strong definition over a weak definition in either input order and retain the duplicate strong definition error. Use the winning definition when applying references to an overridden weak symbol.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround

Include only one definition of the symbol in the link.

## Verification

Use an object exporting `main` with `hlt` and a second object exporting `target` with `nop`. Copy the second object and set the copy's `target` binding to `2` through the C++ object API. The weak copy alone with `main` linked. Adding the original global definition (`1`) failed with `Multiple definition of symbol 'target'` in both orders. Two global definitions also failed, as expected.

Reproduced at `8cb83e1` and `adfa052`. The introducing commit was not traced.
