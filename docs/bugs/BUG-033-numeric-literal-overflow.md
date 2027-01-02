# BUG-033: Numeric literals wrap before range checks

| Field          | Value                                                               |
| -------------- | ------------------------------------------------------------------- |
| Status         | Fixed                                                               |
| Severity       | High                                                                |
| Modules        | Assembler                                                           |
| Parts and nets | [Parser.cpp](../../asm_toolchain/src/asm/Parser.cpp), `parseNumber` |
| Reported       | 2027-01-01, `adfa052`                                               |
| Related        | [BUG-038](BUG-038-bss-counter-wrap.md)                              |

## Affected components

| Component  | State        | Affected from                     | Affected until         |
| ---------- | ------------ | --------------------------------- | ---------------------- |
| Logisim    | Not affected |                                   |                        |
| Schematics | Not affected |                                   |                        |
| PCB        | Not affected |                                   |                        |
| Microcode  | Not affected |                                   |                        |
| Assembler  | Fixed        | Present at `9c87bbc` (2025-10-27) | `392214d` (2027-01-01) |

The fault occurs during assembly. Logisim, the schematics, the PCB and the microcode do not perform this step.

## Description

The parser accumulated decimal, hexadecimal and binary digits in a `uint32_t`. Multiplication and shifts could discard high bits before the operand or directive range check.

## Impact before the fix

An out-of-range literal can silently become a valid byte, address or reservation size. `jmp 0x100001234` transfers control to `0x1234`.

## Fix

### Assembler

`parseNumber` uses `std::from_chars` with the selected base and checks for overflow and unconsumed characters before passing the value to operand and directive checks.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround for earlier versions

Validate generated constants before assembly. Keep byte values within 255 and word values within 65535.

## Verification

The regression tests confirm that overflowing decimal, hexadecimal and binary literals fail without writing an object.

### Before the fix

Reproduced with builds of `9c87bbc` and `adfa052`. `9c87bbc` is the earliest revision tested for this report. The introducing commit was not traced.

`ldi ac, 4294967297` emitted `03 01`. At `adfa052`, hexadecimal `0x100000001` and the equivalent binary literal produced the same bytes. `.word 0x100001234` emitted `12 34`, `ld ac, [0x100001234]` emitted `04 12 34` and `jmp 0x100001234` emitted `75 12 34`.
