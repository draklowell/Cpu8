# BUG-046: Section directives silently discard operands

| Field          | Value                                                                               |
| -------------- | ----------------------------------------------------------------------------------- |
| Status         | Fixed                                                                               |
| Severity       | Medium                                                                              |
| Modules        | Assembler                                                                           |
| Parts and nets | [Directives.cpp](../../asm_toolchain/src/Directives.cpp), `Directives::handlePass1` |
| Reported       | 2027-01-02, `8cb83e1`                                                               |
| Related        | [BUG-035](BUG-035-inline-labels.md)                                                 |

## Affected components

| Component  | State        | Affected from                     | Affected until         |
| ---------- | ------------ | --------------------------------- | ---------------------- |
| Logisim    | Not affected |                                   |                        |
| Schematics | Not affected |                                   |                        |
| PCB        | Not affected |                                   |                        |
| Microcode  | Not affected |                                   |                        |
| Assembler  | Fixed        | Present at `adfa052` (2026-12-30) | `c5e2b1b` (2027-01-02) |

The fault occurs in the host toolchain before execution. The CPU models, boards and microcode do not perform this operation.

## Description

The parser collects operands after a section directive. The handlers for `.text`, `.code`, `.data`, `.rodata` and `.bss` switch sections and return without checking that the operand list is empty.

## Impact

A missing newline can silently remove an instruction. The resulting ROM may consist entirely of fill bytes.

## Fix

### Assembler

Each section switch requires an empty operand list. The diagnostic includes its source location.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround for earlier versions

Place each section switch on its own line.

## Verification

All five section switch names reject arguments and leave the output absent.

### Before the fix

`cpua --no-preprocess` accepted `.text hlt` and emitted an all-fill ROM starting `FF FF`. Putting `hlt` on the following line produced `DD FF`. The single-line form should be diagnosed if it is unsupported.

Reproduced at `8cb83e1` and `adfa052`. The introducing commit was not traced.
