# BUG-054: Output paths can overwrite inputs or each other

| Field          | Value                                                                                                           |
| -------------- | --------------------------------------------------------------------------------------------------------------- |
| Status         | Fixed                                                                                                           |
| Severity       | High                                                                                                            |
| Modules        | Toolchain CLI                                                                                                   |
| Parts and nets | [asm_cli.cpp](../../asm_toolchain/src/asm_cli.cpp), `main` and [ld_cli.cpp](../../asm_toolchain/src/ld_cli.cpp) |
| Reported       | 2027-01-02, `8cb83e1`                                                                                           |
| Related        | [BUG-042](BUG-042-extra-asm-paths.md), [BUG-055](BUG-055-partial-object-output.md)                              |

## Affected components

| Component     | State        | Affected from                     | Affected until         |
| ------------- | ------------ | --------------------------------- | ---------------------- |
| Logisim       | Not affected |                                   |                        |
| Schematics    | Not affected |                                   |                        |
| PCB           | Not affected |                                   |                        |
| Microcode     | Not affected |                                   |                        |
| Toolchain CLI | Fixed        | Present at `adfa052` (2026-12-30) | `e1d209a` (2027-01-02) |

The fault occurs in the host toolchain before execution. The CPU models, boards and microcode do not perform this operation.

## Description

Neither CLI checks whether an output designates an input file. The linker also accepts the same destination for its map and ROM. Inputs have already been read when the writers truncate the files.

## Impact

A valid invocation can destroy its own source or object. When map and ROM paths coincide, the ROM replaces the map without a diagnostic.

## Fix

### Toolchain CLI

The assembler and linker compare normalized paths and existing file identities before opening output files. The linker checks the map against both the ROM and all input objects.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround for earlier versions

Use distinct source, object, map and ROM paths. Store generated artifacts in a separate build directory.

## Verification

Tests confirm that equivalent paths and existing aliases are rejected and preserve the original files.

### Before the fix

Using disposable files only, `cpua --no-preprocess one.s -o one.s` replaced a source containing `nop` with a 16,384-byte ROM. `cpul output.bin provider.o --map provider.o` replaced the input object with text starting `ROM layout`. `cpul tiny.bin tiny.o --map tiny.bin` returned success and left only the ROM.

Reproduced at `8cb83e1` and `adfa052`. The introducing commit was not traced.
