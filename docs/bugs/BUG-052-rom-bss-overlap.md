# BUG-052: ROM and BSS can occupy the same address

| Field          | Value                                                                                 |
| -------------- | ------------------------------------------------------------------------------------- |
| Status         | Fixed                                                                                 |
| Severity       | High                                                                                  |
| Modules        | Linker                                                                                |
| Parts and nets | [SectionMerger.cpp](../../asm_toolchain/src/SectionMerger.cpp), `SectionMerger::plan` |
| Reported       | 2027-01-02, `8cb83e1`                                                                 |
| Related        | [BUG-051](BUG-051-rom-address-limit.md), [BUG-053](BUG-053-flat-bss-limit.md)         |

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

The linker places `.text` and `.rodata` from the ROM base and `.bss` independently from `0x4000` by default. It validates sizes without checking whether the occupied ranges intersect.

## Impact

With a larger ROM limit or `--rom-size 0`, a ROM byte and a writable variable can receive the same address. The map reports both placements as valid.

## Fix

### Linker

The linker compares the ROM and BSS address ranges, including configured ROM fill. Adjacent ranges are allowed.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround for earlier versions

Keep the ROM payload at or below 16 KiB with the default BSS base. Check the map after changing the ROM size.

## Verification

Tests accept a ROM ending immediately before BSS and reject both payload and fill bytes that cross into RAM.

### Before the fix

Export `main`, `last` and `buf`. Put `hlt` at `main`, followed by 16,383 bytes and `last: .byte 99`. Reserve `buf: .res 1` in `.bss`. Linking with `--rom-size 0 --map image.map` succeeded. The map listed both `0x4000 GLOBAL last` and `0x4000 GLOBAL buf`.

Reproduced at `8cb83e1` and `adfa052`. The introducing commit was not traced.
