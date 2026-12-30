# Preliminary instruction set

Reconstructed on 2026-12-30 at commit `969ca3d`. This is a description of implemented behaviour, not an approved specification.

Basis: the semantics below are those of [generate.py](../../microcode/generate.py) executed on the Logisim datapath. They were written down as an independent model and compared with the microcode for all opcodes, and the microcode was compared with Logisim clock by clock. All 222 opcodes matched, with random register and memory contents. BUG numbers refer to the [bug registry](../bugs/README.md). Behaviour marked **[D]** contradicts the probable intent or another implementation. Do not treat those entries as normative before the maintainers decide.

## Encoding

- One opcode byte, `0x00` to `0xDD`, followed by zero, one or two operand bytes. 16-bit operands are big endian. No opcode field structure, numbers were assigned in generation order.
- `[byte]` is an immediate. `[word]` is an immediate for `ldi`, and an absolute address for `ld`, `st`, jumps and calls. The `x` suffix means "address in `Z`".
- `0xDE` to `0xFF` are undefined. The generated ROM halts. Logisim halts and corrupts `FR` (BUG-016).
- The complete list with mnemonics is generated as `microcode/bin/table.csv` by `make microcode`. [table.csv](../../asm_toolchain/src/tools/table.csv) of the assembler has the same opcodes and cycles.

## Flags

`FR` bit 5 is sign `S`, bit 6 is inverted carry `NC`, bit 7 is zero `Z`. `C` below means `not NC`. Logisim and the boards agree on this layout. The emulator does not, see [software-models.md](../software-models.md#flag-register-layout).

- Only the ALU instructions (`0x85` to `0xDA`) and explicit loads of `FR` change flags. Moves, loads, `shl` and `shr` do not.
- After subtraction `C` = 1 means "no borrow".
- After logic instructions `C` comes from the 74181 carry chain: `nand` carry of `AC + (AC and not r)`, `xor` carry of `AC + (not r)`, `nor` and `not` always 0. Treat `C` as undefined after logic instructions. The emulator and the simulator model always give `C` = 0, and no source states the intent.

## Stack

`SP` points to the next free byte. A push writes at `SP` and then decrements. A pop increments and then reads. Words are stored big endian in memory: the low byte is pushed first.

## Instructions

Cycles include the three-cycle fetch of the next opcode. `r` runs through the listed registers in opcode order.

### Control

| Opcode | Mnemonic | Cycles | Operation                                                                                        |
| ------ | -------- | ------ | ------------------------------------------------------------------------------------------------ |
| `00`   | `nop`    | 3      | None                                                                                             |
| `01`   | `inte`   | 4      | Enable interrupts. Effective from the fetch of this same instruction.                            |
| `02`   | `intd`   | 4      | Disable interrupts. Effective from the fetch of this same instruction.                           |
| `1C`   | `inth`   | 11     | Push `PC`. `PCH` and `PCL` both load from `mem[0x1C00 + code]` **[D]** BUG-012. Interrupt entry. |
| `DD`   | `hlt`    | 1      | Stop until reset. No fetch follows.                                                              |

### Load, store, move

Register order R7: `ac, xh, yl, yh, fr, zl, zh`. R5: the first five of R7.

| Opcode                             | Mnemonic             | Cycles | Operation                             |
| ---------------------------------- | -------------------- | ------ | ------------------------------------- |
| `03` to `0F`, odd                  | `ldi r, byte`        | 6      | `r = byte`, R7                        |
| `04` to `10`, even                 | `ld r, [word]`       | 10     | `r = mem[word]`, R7                   |
| `11` `12` `13` `14`                | `ldi x/y/z/sp, word` | 7      | Pair or `SP` = word                   |
| `15` to `19`                       | `ldx r`              | 6      | `r = mem[Z]`, R5                      |
| `1A` `1B` `1D` `1E` `1F` `20` `21` | `st [word], r`       | 10     | `mem[word] = r`, R7. `1C` is `inth`.  |
| `22` to `26`                       | `stx r`              | 6      | `mem[Z] = r`, R5                      |
| `27` to `50`                       | `mov to, from`       | 4      | `to = from`, 42 pairs, see below      |
| `51`                               | `mov sp, z`          | 5      | `SP = Z`                              |
| `52`                               | `mov z, sp`          | 5      | `Z = SP`                              |
| `53`                               | `mov z, pc`          | 5      | `Z` = address of the next instruction |

`mov` opcodes are grouped by source in R7 order (`27`, `2D`, `33`, `39`, `3F`, `45`, `4B` start the groups). Inside a group the destination runs through R7 without the source.

### Stack

| Opcode              | Mnemonic        | Cycles | Operation                                                             |
| ------------------- | --------------- | ------ | --------------------------------------------------------------------- |
| `54` to `5A`        | `push r`        | 6      | `mem[SP] = r`, `SP -= 1`, R7                                          |
| `5B` `5C` `5D` `5E` | `push x/y/z/pc` | 7      | Push low, push high. `pc` is the address of the next instruction.     |
| `5F` to `65`        | `pop r`         | 7      | `r = mem[SP+1]`, `SP += 1`, R7. `SP += 2` before `ba3d454` (BUG-010). |
| `66` `67` `68`      | `pop x/y/z`     | 8      | High = `mem[SP+1]`, low = `mem[SP+2]`, `SP += 2`                      |

### Jumps, calls, returns

Condition order: `nz` (`Z`=0), `z` (`Z`=1), `nc` (`C`=0), `c` (`C`=1), `p` (`S`=0), `m` (`S`=1), always.

| Opcode             | Mnemonic                         | Cycles taken, not taken | Operation when taken                 |
| ------------------ | -------------------------------- | ----------------------- | ------------------------------------ |
| `69` to `75`, odd  | `jnz jz jnc jc jp jm jmp word`   | 9, 5                    | `PC = word`                          |
| `6A` to `76`, even | `jnzx jzx jncx jcx jpx jmx jmpx` | 5, 3                    | `PC = Z`                             |
| `77` to `7D`       | `cnz cz cnc cc cp cm call word`  | 13, 5                   | Push the return address, `PC = word` |
| `7E` to `84`       | `rnz rz rnc rc rp rm ret`        | 8, 3                    | Pop `PC`                             |

When a conditional jump or call with an operand is not taken, `PC` skips the operand. Before `4e8bee4` the two operand bytes were executed as instructions and the instruction took 3 cycles (BUG-009).

### ALU

Register order R6: `ac, xh, yl, yh, zl, zh`. Binary instructions occupy seven opcodes, R6 followed by the immediate form (`addi`, `subi` and so on). Unary instructions occupy six. Binary: 6 cycles, immediate: 8, unary: 5. All write `S`, `NC` and `Z`.

| Opcodes      | Mnemonic | Result                            | Remark                                                                                  |
| ------------ | -------- | --------------------------------- | --------------------------------------------------------------------------------------- |
| `85` to `8B` | `add`    | `AC = AC + r`                     |                                                                                         |
| `8C` to `92` | `sub`    | `AC = AC - r`                     |                                                                                         |
| `93` to `99` | `nand`   | `AC = not (AC and r)`             |                                                                                         |
| `9A` to `A0` | `xor`    | `AC = AC xor r`                   |                                                                                         |
| `A1` to `A7` | `nor`    | `AC = not (AC or r)`              |                                                                                         |
| `A8` to `AE` | `adc`    | `AC = AC + r + C`                 |                                                                                         |
| `AF` to `B5` | `sbb`    | `AC = AC - r - 1 + C`             | `AC - r - C` before `fa98859` (BUG-011).                                                |
| `B6` to `BB` | `inc`    | `r = r + 1`                       |                                                                                         |
| `BC` to `C1` | `dec`    | `r = r - 1`                       |                                                                                         |
| `C2` to `C7` | `icc`    | `r = r + C`                       |                                                                                         |
| `C8` to `CD` | `dcb`    | `r = r - 1 + C`                   | `r - C` before `fa98859` (BUG-011).                                                     |
| `CE` to `D3` | `not`    | `r = not r`                       |                                                                                         |
| `D4` to `DA` | `cmp`    | Flags of `AC - r`, nothing stored | `Z` = 1 when `AC = r`, `C` = 1 when `AC >= r`. `AC - r - 1` before `db00d5d` (BUG-008). |

| Opcode | Mnemonic | Cycles | Operation                                  |
| ------ | -------- | ------ | ------------------------------------------ |
| `DB`   | `shl`    | 4      | `AC = AC << 1`, bit 0 = 0, flags unchanged |
| `DC`   | `shr`    | 4      | `AC = AC >> 1`, bit 7 = 0, flags unchanged |

## Disagreements between implementations

"Boards" means the tracked netlists run in the Python simulator. The current state of the physical machine is not known. Emulator faults are described in [software-models.md](../software-models.md).

| Topic                | Microcode and Logisim      | Boards                                                                           | Emulator                                  | Reference               |
| -------------------- | -------------------------- | -------------------------------------------------------------------------------- | ----------------------------------------- | ----------------------- |
| `FR` layout          | `S` 5, `NC` 6, `Z` 7       | Same                                                                             | `Z` 0, `NC` 1, `S` 2                      | Emulator fault          |
| `Z` value            | Result is zero             | Wrong for most results                                                           | Result is zero                            | BUG-001                 |
| Not-taken jump, call | Skips the operand          | Executes the operand until the ROMs are reprogrammed                             | Skips the operand                         | BUG-009                 |
| Byte `pop`           | `SP += 1`                  | `SP += 2` until the ROMs are reprogrammed                                        | `SP += 1`                                 | BUG-010                 |
| `cmp`                | `AC - r`                   | `AC - r - 1` until the ROMs are reprogrammed                                     | `AC - r`, wrong register for most opcodes | BUG-008, emulator fault |
| `sbb`, `dcb`         | Subtract 1 if `C` = 0      | Use their own carry output, and the inverted `C` until the ROMs are reprogrammed | Subtract 1 if `C` = 0                     | BUG-011, BUG-006        |
| `adc`, `icc`         | Add `C`                    | Use their own carry output                                                       | Add `C`                                   | BUG-006                 |
| `shl`, `shr`         | Shift, keep flags          | Shift a stale bus value                                                          | Shift, set `S` and `Z`, clear `C`         | BUG-006, emulator fault |
| Stack address        | Write, then decrement      | Same                                                                             | Decrement, then write                     | Emulator fault          |
| `ret`, word `pop`    | Correct                    | Correct                                                                          | Bytes exchanged, `SP += 4`                | Emulator fault          |
| `ldx`                | Loads `mem[Z]`             | Same                                                                             | Loads the low byte of the address         | Emulator fault          |
| Interrupts           | Implemented, vector defect | Enable state is lost after one clock                                             | Not implemented                           | BUG-012, BUG-013        |
| Initial `SP`         | 0                          | 0                                                                                | `0xFFFF`                                  | Emulator fault          |
| ALU cycles           | 6, 8, 5                    | Same                                                                             | 5, 7, 5. `sbbi` returns 5.                | Emulator fault          |

## Decisions needed for a normative specification

1. Interrupt vector (BUG-012): correct the microcode, or document the present behaviour?
1. Carry after logic instructions and flags after shifts.
1. Reset values of registers and `SP`.
1. Whether `inth` should disable interrupts and save `FR`.
1. Purpose of `NotWait`, which repeats the current microinstruction instead of pausing it. See [cpu.md](cpu.md#halt-and-wait).
1. Behaviour of undefined opcodes.
