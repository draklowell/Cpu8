# BUG-039: Linker accepts BSS beyond the 16-bit address space

| Field          | Value                                                                                      |
| -------------- | ------------------------------------------------------------------------------------------ |
| Status         | Fixed                                                                                      |
| Severity       | High                                                                                       |
| Modules        | Linker                                                                                     |
| Parts and nets | [SectionMerger.cpp](../../asm_toolchain/src/link/SectionMerger.cpp), `SectionMerger::plan` |
| Reported       | 2027-01-01, `adfa052`                                                                      |
| Related        | [BUG-038](BUG-038-bss-counter-wrap.md)                                                     |

## Affected components

| Component  | State        | Affected from                     | Affected until         |
| ---------- | ------------ | --------------------------------- | ---------------------- |
| Logisim    | Not affected |                                   |                        |
| Schematics | Not affected |                                   |                        |
| PCB        | Not affected |                                   |                        |
| Microcode  | Not affected |                                   |                        |
| Linker     | Fixed        | Present at `9c87bbc` (2025-10-27) | `7e73d1c` (2027-01-01) |

The fault occurs during linking. Logisim, the schematics, the PCB and the microcode do not perform this step.

## Description

The linker accumulated reservations in `bss_cursor` without checking the end address against `0x10000`. The default base is `0x4000`, so at most 49,152 bytes fit even if every remaining address is RAM.

## Impact before the fix

A successful link can describe storage beyond `0xFFFF`. Relocation checks only catch out-of-range addresses used by individual relocations. A buffer can start at a valid address and still extend past the end of memory.

## Fix

### Linker

The linker computes the end of each reservation using 64-bit arithmetic. It rejects any contribution whose exclusive end exceeds `0x10000` before advancing the cursor.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround for earlier versions

Sum `.bss` sizes across all inputs and check the available RAM, including space for the stack.

## Verification

The corrected linker accepts 49,152 bytes and rejects 49,153 bytes at the default base. Tests cover a single reservation and a split across objects.

### Before the fix

Reproduced with builds of `9c87bbc` and `adfa052`. `9c87bbc` is the earliest revision tested for this report. The introducing commit was not traced.

`cpua --object` and `cpul` accepted the following source. The reported `.bss` size was 49,153 bytes. Its last byte would be at `0x10000`.

```asm
.global main
main:
hlt
.bss
.res 49153
```
