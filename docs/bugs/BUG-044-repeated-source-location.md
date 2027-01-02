# BUG-044: Repeated line markers reorder text bytes

| Field          | Value                                                                                  |
| -------------- | -------------------------------------------------------------------------------------- |
| Status         | Open                                                                                   |
| Severity       | High                                                                                   |
| Modules        | Assembler                                                                              |
| Parts and nets | [Pass2.cpp](../../asm_toolchain/src/Pass2.cpp), `matchTextItem` and `Assembler::pass2` |
| Reported       | 2027-01-02, `8cb83e1`                                                                  |
| Related        | [BUG-035](BUG-035-inline-labels.md)                                                    |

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

Pass 2 matches the next text data item by file, line and column for every directive in `.text`. Preprocessor line markers can assign identical coordinates to distinct directives. An earlier `.text` can consume a later `.byte` before intervening instructions.

## Impact

The output length still matches pass 1. A data byte can become the first opcode and label offsets can identify the wrong bytes.

## Fix

### Assembler

Proposed, not implemented. Associate each emitted data item with its directive by position in the parsed program. Use source coordinates for diagnostics only.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround

Keep source coordinates unique or remove line markers from already preprocessed input.

## Verification

Pass the following preprocessed input to `cpua --no-preprocess`. It emitted `12 00 DD`. Removing the two markers produced the expected `00 12 DD`. The default preprocessor path also reproduced the error with `#line 1 "shared.s"` in place of each marker.

```asm
# 1 "shared.s"
.text
nop
# 1 "shared.s"
.byte 0x12
hlt
```

Reproduced at `8cb83e1` and `adfa052`. The introducing commit was not traced.
