# BUG-050: Relocations can overwrite the next input section

| Field          | Value                                                                                  |
| -------------- | -------------------------------------------------------------------------------------- |
| Status         | Fixed                                                                                  |
| Severity       | High                                                                                   |
| Modules        | Linker                                                                                 |
| Parts and nets | [RelocResolver.cpp](../../asm_toolchain/src/RelocResolver.cpp), `RelocResolver::apply` |
| Reported       | 2027-01-02, `8cb83e1`                                                                  |
| Related        | [BUG-049](BUG-049-word-relocation-offset.md)                                           |

## Affected components

| Component  | State        | Affected from                     | Affected until         |
| ---------- | ------------ | --------------------------------- | ---------------------- |
| Logisim    | Not affected |                                   |                        |
| Schematics | Not affected |                                   |                        |
| PCB        | Not affected |                                   |                        |
| Microcode  | Not affected |                                   |                        |
| Linker     | Fixed        | Present at `adfa052` (2026-12-30) | `61e4687` (2027-01-02) |

The fault occurs in the host toolchain before execution. The CPU models, boards and microcode do not perform this operation.

## Description

The linker checks the two bytes of an `ABS16` patch against the combined buffer. It never checks that both bytes belong to the originating object's section.

## Impact

An invalid object can change another object's code or constants. Whether the link succeeds depends on the size of later inputs.

## Fix

### Linker

The linker verifies that both bytes of a relocation fit in the originating input section before applying it to the merged buffer.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround for earlier versions

Check each relocation against its own input section size before linking externally produced objects.

## Verification

Tests reject an ABS16 patch that straddles a `.text` or `.rodata` input boundary.

### Before the fix

The first object contained `main: nop` and a two-byte `.rodata` reference to an external `target`. The second defined `target: nop` and contained `AB CD` in `.rodata`. Offset zero yielded `00 00 00 01 AB CD`. Setting the first object's relocation offset to 1 through the C++ object API and serializing it yielded `00 00 00 00 01 CD`. The patch replaced the second object's `AB` with `01`. Removing the second object's data caused the same relocation to fail the bounds check.

Reproduced at `8cb83e1` and `adfa052`. The introducing commit was not traced.
