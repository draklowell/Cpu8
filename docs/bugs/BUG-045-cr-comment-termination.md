# BUG-045: Comments swallow later lines in CR-only source

| Field          | Value                                                           |
| -------------- | --------------------------------------------------------------- |
| Status         | Open                                                            |
| Severity       | Medium                                                          |
| Modules        | Assembler                                                       |
| Parts and nets | [Parser.cpp](../../asm_toolchain/src/Parser.cpp), `Parser::lex` |
| Reported       | 2027-01-02, `8cb83e1`                                           |
| Related        | [BUG-044](BUG-044-repeated-source-location.md)                  |

## Affected components

| Component  | State        | Affected from                     | Affected until |
| ---------- | ------------ | --------------------------------- | -------------- |
| Logisim    | Not affected |                                   |                |
| Schematics | Not affected |                                   |                |
| PCB        | Not affected |                                   |                |
| Microcode  | Not affected |                                   |                |
| Assembler  | Affected     | Present at `adfa052` (2026-12-30) |                |

The fault occurs in the host toolchain before execution. The CPU models, boards and microcode do not perform this operation.

## Description

The lexer recognizes CR, LF and CRLF line endings. Both comment loops stop only at LF. A comment in a CR-only file consumes subsequent instructions through the end of the file.

## Impact

The assembler can return success with a truncated program. A missing `hlt` lets execution continue into ROM fill.

## Fix

### Assembler

Proposed, not implemented. Stop both comment loops at CR or LF and let the existing newline logic consume the terminator.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround

Convert CR-only source to LF or CRLF before assembling.

## Verification

With preprocessing disabled, the bytes represented by `nop ; first\rhlt\r` produced `00 FF` at the start of the ROM. The same happened with `// first`. A CR-only file without the comment and a CRLF file with the comment both produced `00 DD`.

Reproduced at `8cb83e1` and `adfa052`. The introducing commit was not traced.
