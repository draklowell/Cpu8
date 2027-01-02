# BUG-053: Flat ROM assembly accepts impossible BSS sizes

| Field          | Value                                                                                                                  |
| -------------- | ---------------------------------------------------------------------------------------------------------------------- |
| Status         | Fixed                                                                                                                  |
| Severity       | Medium                                                                                                                 |
| Modules        | Assembler CLI                                                                                                          |
| Parts and nets | [asm_cli.cpp](../../asm_toolchain/src/asm_cli.cpp), `main` flat ROM output                                             |
| Reported       | 2027-01-02, `8cb83e1`                                                                                                  |
| Related        | [BUG-038](BUG-038-bss-counter-wrap.md), [BUG-039](BUG-039-bss-address-limit.md), [BUG-052](BUG-052-rom-bss-overlap.md) |

## Affected components

| Component     | State        | Affected from                     | Affected until         |
| ------------- | ------------ | --------------------------------- | ---------------------- |
| Logisim       | Not affected |                                   |                        |
| Schematics    | Not affected |                                   |                        |
| PCB           | Not affected |                                   |                        |
| Microcode     | Not affected |                                   |                        |
| Assembler CLI | Fixed        | Present at `adfa052` (2026-12-30) | `61e4687` (2027-01-02) |

The fault occurs in the host toolchain before execution. The CPU models, boards and microcode do not perform this operation.

## Description

The flat output path checks initialized data and relocations but never validates the BSS extent. The linker enforces BUG-039 for object input. The assembler's 32-bit reservation check alone does not enforce the 16-bit memory limit.

## Impact

With no symbolic references, the same program can succeed as a flat ROM and fail at link time. A declared buffer can exceed the available address space.

## Fix

### Assembler CLI

The assembler checks flat BSS against the same address limit and RAM base used by the linker.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround for earlier versions

Build an object and run `cpul` to validate the aggregate BSS extent.

## Verification

Tests accept a flat image with 49,152 reserved bytes and reject 49,153.

### Before the fix

Assemble the input below with `cpua --no-preprocess`. Flat output succeeded and started with `DD`. Building an object and linking it failed with `.bss exceeds the 16-bit address space`. Reducing the count to 49,152 made the link succeed. The flat path also accepted `.res 4294967295`.

```asm
.global main
main:
hlt
.bss
.res 49153
```

Flat output accepted the oversized reservation at both `adfa052` and `8cb83e1`. The older linker also accepted it before BUG-039 was fixed. The introducing commit was not traced.
