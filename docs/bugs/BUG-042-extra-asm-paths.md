# BUG-042: Extra input paths can overwrite assembly source

| Field          | Value                                                                                |
| -------------- | ------------------------------------------------------------------------------------ |
| Status         | Fixed                                                                                |
| Severity       | High                                                                                 |
| Modules        | Assembler CLI                                                                        |
| Parts and nets | [asm_cli.cpp](../../asm_toolchain/src/asm_cli.cpp), `main` and `determineOutputPath` |
| Reported       | 2027-01-02, `8cb83e1`                                                                |
| Related        | [BUG-054](BUG-054-overlapping-file-paths.md)                                         |

## Affected components

| Component     | State        | Affected from                     | Affected until         |
| ------------- | ------------ | --------------------------------- | ---------------------- |
| Logisim       | Not affected |                                   |                        |
| Schematics    | Not affected |                                   |                        |
| PCB           | Not affected |                                   |                        |
| Microcode     | Not affected |                                   |                        |
| Assembler CLI | Fixed        | Present at `adfa052` (2026-12-30) | `e1d209a` (2027-01-02) |

The fault occurs in the host toolchain before execution. The CPU models, boards and microcode do not perform this operation.

## Description

`cpua` accepts more positional paths than its usage permits. Without `-o`, it treats the second path as the output and silently ignores the rest. With `-o`, it ignores every positional path after the first.

## Impact

A mistaken multi-file invocation can overwrite the second source with a ROM. With an explicit output, a successful build can silently omit other files.

## Fix

### Assembler CLI

`cpua` requires one source and one output. It rejects excess positional paths and repeated `-o` options before writing anything.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround for earlier versions

Run `cpua --object` once per source with distinct output paths. Pass the resulting objects to `cpul`.

## Verification

The regression test checks that excess paths fail and leave both sources intact.

### Before the fix

Using disposable copies only, put `nop` in `one.s` and `hlt` in `two.s`. `cpua --no-preprocess one.s two.s three.bin` returned success, replaced `two.s` with a 16,384-byte image and did not create `three.bin`. With fresh copies and `-o combined.bin` in place of `three.bin`, the image began `00 FF` and omitted `hlt` (`DD`).

Reproduced at `8cb83e1` and `adfa052`. The introducing commit was not traced.
