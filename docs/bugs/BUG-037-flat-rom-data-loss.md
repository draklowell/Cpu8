# BUG-037: Flat ROM output silently drops initialized data

| Field          | Value                                                                |
| -------------- | -------------------------------------------------------------------- |
| Status         | Fixed                                                                |
| Severity       | High                                                                 |
| Modules        | Assembler                                                            |
| Parts and nets | [asm_cli.cpp](../../asm_toolchain/cli/asm_cli.cpp), flat output path |
| Reported       | 2027-01-01, `adfa052`                                                |
| Related        | None                                                                 |

## Affected components

| Component  | State        | Affected from                     | Affected until         |
| ---------- | ------------ | --------------------------------- | ---------------------- |
| Logisim    | Not affected |                                   |                        |
| Schematics | Not affected |                                   |                        |
| PCB        | Not affected |                                   |                        |
| Microcode  | Not affected |                                   |                        |
| Assembler  | Fixed        | Present at `9c87bbc` (2025-10-27) | `9b0abf6` (2027-01-01) |

The fault occurs during assembly. Logisim, the schematics, the PCB and the microcode do not perform this step.

## Description

The assembler built a `.data` section but passed only `.text` and `.rodata` to [ImageWriter.cpp](../../asm_toolchain/src/binary_generator/ImageWriter.cpp). With no relocations it could report success while dropping initialized bytes. The [assembly guide](../../asm_toolchain/docs/ASM_DOCUMENTATION.md) described `.data` as usable for ROM tables.

## Impact before the fix

A program can ship without its initialized table. Object output preserves the bytes, but [SectionMerger.cpp](../../asm_toolchain/src/link/SectionMerger.cpp) rejects initialized `.data` at link time.

## Fix

### Assembler

`cpua` rejects nonempty initialized `.data` before writing a flat ROM. Object output still preserves the section. The guide now uses `.rodata` for ROM tables.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround for earlier versions

Use `.rodata` for ROM tables and `.bss` for RAM storage. Copy initial values in startup code when necessary.

## Verification

The regression test confirms that flat output fails without creating a ROM. Object creation succeeds and the linker diagnoses the unsupported section.

### Before the fix

Reproduced with builds of `9c87bbc` and `adfa052`. `9c87bbc` is the earliest revision tested for this report. The introducing commit was not traced.

Assemble the following with `cpua --no-preprocess`. The ROM starts with `DD` followed by fill bytes. At `adfa052`, `cpua --object` followed by `cpul` reported `initialized .data not supported`.

```asm
.global main
main:
hlt
.data
.word 0x1234
```
