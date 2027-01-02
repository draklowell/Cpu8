# BUG-041: Defining a new symbol discards its offset

| Field          | Value                                                                             |
| -------------- | --------------------------------------------------------------------------------- |
| Status         | Fixed                                                                             |
| Severity       | Low                                                                               |
| Modules        | Assembler                                                                         |
| Parts and nets | [SymbolTable.cpp](../../asm_toolchain/src/SymbolTable.cpp), `SymbolTable::define` |
| Reported       | 2027-01-02, `6596156`                                                             |
| Related        | None                                                                              |

## Affected components

| Component  | State        | Affected from          | Affected until         |
| ---------- | ------------ | ---------------------- | ---------------------- |
| Logisim    | Not affected |                        |                        |
| Schematics | Not affected |                        |                        |
| PCB        | Not affected |                        |                        |
| Microcode  | Not affected |                        |                        |
| Assembler  | Fixed        | `234549a` (2025-10-15) | `0a77428` (2027-01-02) |

Only the C++ symbol table stores these offsets. The CPU and its models do not perform this operation.

## Description

`SymbolTable::define` assigned the supplied offset only to an existing declaration. When inserting a new name, it left `Symbol::value` at its default of zero.

## Impact before the fix

Callers defining a symbol directly received and stored an incorrect address for any nonzero offset. At `6596156`, [Pass1.cpp](../../asm_toolchain/src/Pass1.cpp) called `declare` and assigned the location counter directly, so the assembler CLI bypassed the faulty method.

## Fix

### Assembler

`define` uses `declare` to obtain the symbol, checks for redefinition and assigns the section, offset and binding in one place.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround for earlier versions

Call `declare` before `define` for the same name.

## Verification

The [symbol table regression test](../../asm_toolchain/tests/test_symbol_table.cpp) failed for a new name at `6596156`. After the fix, both `define` and `fnd` returned 42 for both symbols. Run the test with `uv run --locked python -m pytest tests/test_asm_toolchain.py::test_symbol_offsets`.

### Before the fix

A C++17 test compiled against `6596156` defined two text symbols at offset 42. For a new name, both `define` and a subsequent `fnd` returned a value of 0. For a name previously passed to `declare`, both returned 42.
