# Assembler and linker audit

The [preliminary ISA](architecture/isa.md), generated [microcode](../microcode/generate.py) and assembler agree on all 222 opcodes. The [toolchain registry](bugs/README.md#assembly-toolchain) records the faults found at `adfa052` and their fixes.

## Findings

- [BUG-031](bugs/BUG-031-immediate-width.md) and [BUG-032](bugs/BUG-032-missing-register-encoding.md) combined to turn `ldi z, 0x00DD` into `nop` and `hlt`. The assembler now emits `13 00 DD`. Both passes use the same encoding table with the actual registers in the lookup key.
- [Example.S](../asm_toolchain/examples_asm/Example.S) now loads a byte with `ld zl, [n]`. The old `ld z, [n]` is rejected. [Example1.S](../asm_toolchain/examples_asm/Example1.S) exports `main` and loads the address into `z`. [test_mini.s](../asm_toolchain/examples_asm/test_mini.s) uses `ac` for the low byte of `x`.
- All nine example sources assembled and linked into seven ROMs. The [multiplication example](../asm_toolchain/examples_asm/mul/mul.s) passed all 65,536 unsigned byte pairs in an independent instruction interpreter. Physical boards were not tested.

## Verification and reproduction

Regenerating the [encoder table](../asm_toolchain/src/asm/EncodeTable.inc.hpp) from the microcode CSV produced a byte-for-byte match. The [generator](../asm_toolchain/src/tools/gen_encode_table.py) ignores cycle fields. The [assembler CSV](../asm_toolchain/src/tools/table.csv) now matches the generated CSV, including the 12 minimum cycle counts affected by [BUG-009](bugs/BUG-009-untaken-branch-operand.md).

For all 222 opcodes and 16 flag and interrupt contexts, the number of program counter increments before the final fetch or halt matched the operand width. The linked [ExampleAll.S](../asm_toolchain/examples_asm/ExampleAll.S) matched all 301 instruction bytes, its two target instructions, the constant and ROM fill. Nine additional full instruction streams matched using byte values 0, 90 and 255 crossed with word values 256, 4660 and 65535. Separate two-object checks verified references into code, constants and RAM. These tests compare bytes and control signals. They do not establish execution correctness on fabricated boards.

`make test` builds the tools in a temporary directory and checks the table, instruction encodings, diagnostics and linked output. To inspect the two original failures manually, run these commands from the project root. The first dump should show `13 00 DD 03 5A DD` and the second `0E 40 00`.

```bash
make asm microcode
bin=build/asm_toolchain/bin
printf 'ldi z, 0x00dd\nldi ac, 0x5a\nhlt\n' > build/width.s
"$bin/cpua" --no-preprocess build/width.s build/width.bin
od -An -tx1 -N6 build/width.bin
"$bin/cpua" --object asm_toolchain/examples_asm/Example.S build/example.o
"$bin/cpul" build/example.bin build/example.o
od -An -tx1 -j18 -N3 build/example.bin
```
