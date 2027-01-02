# BUG-043: Preprocessing can select a different source file

| Field          | Value                                                                 |
| -------------- | --------------------------------------------------------------------- |
| Status         | Open                                                                  |
| Severity       | High                                                                  |
| Modules        | Assembler CLI                                                         |
| Parts and nets | [asm_cli.cpp](../../asm_toolchain/src/asm_cli.cpp), `runPreprocessor` |
| Reported       | 2027-01-02, `8cb83e1`                                                 |
| Related        | [BUG-042](BUG-042-extra-asm-paths.md)                                 |

## Affected components

| Component     | State        | Affected from                     | Affected until |
| ------------- | ------------ | --------------------------------- | -------------- |
| Logisim       | Not affected |                                   |                |
| Schematics    | Not affected |                                   |                |
| PCB           | Not affected |                                   |                |
| Microcode     | Not affected |                                   |                |
| Assembler CLI | Affected     | Present at `adfa052` (2026-12-30) |                |

The fault occurs in the host toolchain before execution. The CPU models, boards and microcode do not perform this operation.

## Description

The assembler passes a command string containing the input path to `popen`. The shell expands variables inside double quotes, so the path reaching `cpp` can differ from the one supplied to `cpua`.

## Impact

The build can succeed using another file. The resulting ROM can contain unrelated instructions.

## Fix

### Assembler CLI

Proposed, not implemented. Invoke the preprocessor with a separate argument for the literal input path. Preserve output capture and exit status checks.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround

Preprocess separately with the path passed literally, then assemble that output with `--no-preprocess`.

## Verification

Place `hlt` in a file literally named `name$CASE.S` and `nop` in `name.S`. With `CASE` empty, `cpua 'name$CASE.S' name.bin` emitted `00`. Adding `--no-preprocess` emitted the expected `DD`.

Reproduced at `8cb83e1` and `adfa052`. The introducing commit was not traced.
