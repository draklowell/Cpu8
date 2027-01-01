# BUG-035: Parser rejects statements after a label

| Field          | Value                                                                 |
| -------------- | --------------------------------------------------------------------- |
| Status         | Fixed                                                                 |
| Severity       | Medium                                                                |
| Modules        | Assembler                                                             |
| Parts and nets | [Parser.cpp](../../asm_toolchain/src/asm/Parser.cpp), `Parser::parse` |
| Reported       | 2027-01-01, `adfa052`                                                 |
| Related        | [BUG-034](BUG-034-directive-strings.md)                               |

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

The [assembly guide](../../asm_toolchain/docs/ASM_DOCUMENTATION.md) allows a label and instruction on one line and shows labels followed by directives. The parser required a line beginning with an identifier and colon to contain exactly those two tokens.

## Impact before the fix

Examples copied from the guide fail before instruction or directive parsing. Moving a quoted directive to the next line still leaves BUG-034.

## Fix

### Assembler

The parser emits the leading label before consuming the rest of the line. It keeps the original token locations for instructions and directives.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround for earlier versions

Place each label on its own line before the instruction or directive.

## Verification

The linked regression program resolves `done: ld ac, [message]` at `0x0008` and the inline string label `message` at `0x000C`.

### Before the fix

Reproduced with builds of `9c87bbc` and `adfa052`. `9c87bbc` is the earliest revision tested for this report. The introducing commit was not traced.

`cpua --no-preprocess` rejected both `label: nop` and `n: .res 4` with `Unexpected tokens after label definition`. The first case uses a valid instruction with no operands and isolates the label rule.
