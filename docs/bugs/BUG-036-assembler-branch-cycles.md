# BUG-036: Assembler CSV understates untaken branch cycles

| Field          | Value                                                             |
| -------------- | ----------------------------------------------------------------- |
| Status         | Fixed                                                             |
| Severity       | Low                                                               |
| Modules        | Assembler metadata                                                |
| Parts and nets | [table.csv](../../asm_toolchain/src/tools/table.csv), `minCycles` |
| Reported       | 2027-01-01, `adfa052`                                             |
| Related        | [BUG-009](BUG-009-untaken-branch-operand.md)                      |

## Affected components

| Component          | State        | Affected from          | Affected until         |
| ------------------ | ------------ | ---------------------- | ---------------------- |
| Logisim            | Not affected |                        |                        |
| Schematics         | Not affected |                        |                        |
| PCB                | Not affected |                        |                        |
| Microcode          | Not affected |                        |                        |
| Assembler metadata | Fixed        | `4e8bee4` (2026-12-30) | `1d59515` (2027-01-01) |

The stale timing field is confined to the assembler CSV. The microcode and Logisim already contain the fix for BUG-009. The schematics and PCB do not use the CSV.

## Description

The fix for BUG-009 added two program counter increments to the untaken path of conditional jumps and calls with word operands. The assembler CSV retained the old minimum of 3 cycles. The current minimum is 5.

## Impact before the fix

Timing estimates based on this table undercount each untaken `jnz`, `jz`, `jnc`, `jc`, `jp`, `jm`, `cnz`, `cz`, `cnc`, `cc`, `cp` and `cm` by two cycles. [The encoder generator](../../asm_toolchain/src/tools/gen_encode_table.py) reads opcodes and mnemonics only. The mismatch does not change program bytes.

## Fix

### Assembler metadata

The 12 minimum counts are now 5. The regression suite compares the full assembler CSV with the table produced by `make microcode`.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround for earlier versions

Run `make microcode` and use `microcode/bin/table.csv` for timing estimates.

## Verification

After the update both CSV files were byte-identical. Regenerating `EncodeTable.inc.hpp` also yielded an exact match.

### Before the fix

`4e8bee4` added `SkipWord` to both conditional paths in [generate.py](../../microcode/generate.py) and left the assembler table unchanged. At `adfa052`, `diff -u asm_toolchain/src/tools/table.csv microcode/bin/table.csv` showed exactly 12 changed minimum counts. Regenerating the encoder from the new CSV produced identical bytes.
