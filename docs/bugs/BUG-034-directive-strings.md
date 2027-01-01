# BUG-034: Directive parser rejects quoted strings

| Field          | Value                                                                            |
| -------------- | -------------------------------------------------------------------------------- |
| Status         | Fixed                                                                            |
| Severity       | Medium                                                                           |
| Modules        | Assembler                                                                        |
| Parts and nets | [Parser.cpp](../../asm_toolchain/src/asm/Parser.cpp), directive argument parsing |
| Reported       | 2027-01-01, `adfa052`                                                            |
| Related        | [BUG-035](BUG-035-inline-labels.md)                                              |

## Affected components

| Component  | State        | Affected from                     | Affected until         |
| ---------- | ------------ | --------------------------------- | ---------------------- |
| Logisim    | Not affected |                                   |                        |
| Schematics | Not affected |                                   |                        |
| PCB        | Not affected |                                   |                        |
| Microcode  | Not affected |                                   |                        |
| Assembler  | Fixed        | Present at `9c87bbc` (2025-10-27) | `4490d9b` (2027-01-01) |

The fault occurs during assembly. Logisim, the schematics, the PCB and the microcode do not perform this step.

## Description

The lexer emitted `TokenKind::String`, but the directive parser accepted only numbers and identifiers. The string decoder in [Directives.cpp](../../asm_toolchain/src/asm/Directives.cpp) never received quoted literals.

## Impact before the fix

The documented `.ascii` and `.asciz` forms fail even when the directive is alone on its line. Quoted `.byte` operands also fail.

## Fix

### Assembler

The directive parser forwards string tokens with their quotes and escapes intact. [Directives.cpp](../../asm_toolchain/src/asm/Directives.cpp) checks each directive and decodes the strings.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround for earlier versions

Use `.byte 0x48, 0x69, 0` for the zero-terminated string `Hi`.

## Verification

The linked regression image contains the expected quoted `.byte`, newline, escaped quote and `.asciz` terminator. An unsupported escape fails during assembly.

### Before the fix

Reproduced with builds of `9c87bbc` and `adfa052`. `9c87bbc` is the earliest revision tested for this report. The introducing commit was not traced.

`cpua --no-preprocess` rejected `.ascii "Hi"` and `.asciz "Hi"` individually with `Unexpected token in directive arguments`. At `adfa052`, `.byte "abc"` failed at the opening quote as well.
