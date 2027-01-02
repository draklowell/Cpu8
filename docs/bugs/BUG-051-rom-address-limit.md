# BUG-051: The linker accepts code beyond address 0xFFFF

| Field          | Value                                                                                                                                      |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| Status         | Open                                                                                                                                       |
| Severity       | High                                                                                                                                       |
| Modules        | Linker                                                                                                                                     |
| Parts and nets | [SectionMerger.cpp](../../asm_toolchain/src/SectionMerger.cpp), `SectionMerger::plan` and [Linker.cpp](../../asm_toolchain/src/Linker.cpp) |
| Reported       | 2027-01-02, `8cb83e1`                                                                                                                      |
| Related        | [BUG-052](BUG-052-rom-bss-overlap.md), [BUG-039](BUG-039-bss-address-limit.md)                                                             |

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

The linker checks the total ROM payload against a 32-bit size and checks the entry against the generated image. Neither check enforces the CPU's [16-bit address space](../architecture/cpu.md). `--rom-size 0` removes the default image size limit.

## Impact

An exported function or entry can have address `0x10000`. The program counter cannot reach it. A successful link does not guarantee that all code is addressable.

## Fix

### Linker

Proposed, not implemented. Use wide arithmetic to check that the ROM origin plus the aligned payload does not exceed `0x10000`. Validate the selected entry against the CPU address range as well.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround

Keep the default size limit or enforce the target's capacity before linking.

## Verification

Export `main` at an initial `hlt`, append 65,535 data bytes and export `last` at another `hlt`. With `--rom-size 0 --map image.map`, `cpul` wrote 65,537 bytes and listed `0x10000 GLOBAL last`. Selecting `--entry last` also succeeded. Reducing the data by one byte placed `last` at `0xFFFF`.

Reproduced at `8cb83e1` and `adfa052`. The introducing commit was not traced.
