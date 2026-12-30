# Simulation results

BUG numbers refer to the [bug registry](../../docs/bugs/README.md), F numbers to [findings.md](findings.md).

Run on 2026-12-30 at commit `969ca3d`. All scripts were temporary and lived outside the repository, so this page records the method, the scope and small programs that reproduce each result. No circuit, netlist, microcode or production source was changed.

## Models compared

| Model             | What was run                                                                                                                                                              |
| ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Reference         | Independent Python model of the datapath in [datapath-control.md](../architecture/datapath-control.md), driven by `microcode/bin/rom*.bin`, with a gate-level 74181 model |
| ISA model         | Hand-written semantics of [isa.md](../architecture/isa.md), arithmetic without reference to the 74181                                                                     |
| Logisim           | Circuit `CPU` of `main.circ` on 4.0.0 through the Java bridge described in [logisim.md](../tooling/logisim.md)                                                            |
| Netlist simulator | [simulator/](../../simulator) with tracked netlists and `PERIOD` 800                                                                                                      |
| Emulator          | [emulator.cpp](../../emulator/src/emulator.cpp) linked to a small driver                                                                                                  |

## Results

| Test                                                                                                                             | Scope                                       | Result                                                               |
| -------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------- | -------------------------------------------------------------------- |
| Logisim against reference, all visible registers, `PC`, `SP`, address, step, bus, `MR`, `MW`, `IntAck`, `NotHalt` in every clock | 222 opcodes, 6 random states, 58,489 clocks | Match, except bits 0 to 4 of `FR` when loaded from the bus (BUG-015) |
| Same with `Irq` raised at four different clocks                                                                                  | 222 opcodes, 4 states, 50,745 clocks        | Match                                                                |
| Same with random `NotWait` cycles                                                                                                | 222 opcodes, 3 states, 28,958 clocks        | Match with the model "only the step counter stops" (F13)             |
| ISA model against reference: registers, flags, memory, `PC`, `SP`, cycles                                                        | 221 opcodes without `inth`, 60 states each  | Match, 13,320 cases                                                  |
| Netlist simulator against reference at the final fetch                                                                           | 222 opcodes, 1 state each                   | 132 match. 90 differ, see below.                                     |
| Emulator against ISA model, with flags converted to its layout                                                                   | 221 opcodes, 60 states each                 | Differences in F5, F6, BUG-010 to F19                                |
| Control store scan                                                                                                               | All opcodes, flags, interrupt states, steps | No load without driver. Memory is never both source and target.      |
| ALU flags through the MCP tool `verify_truth_table`                                                                              | 8 vectors                                   | Pass                                                                 |
| `FlagRegister` load, hold and reset through the MCP tool `simulate_sequential`                                                   | 7 rows                                      | Pass, flags in bits 5 to 7                                           |

The first version of the Logisim comparison stopped before the tested instruction and passed without testing it. The numbers above come from the corrected version, which samples the complete instruction and the first step of the next one.

`ARG` was excluded from the comparison while it is not in use, because of its early and stray loads (BUG-006). Its use is covered through the bus, ALU results and flags.

### Netlist differences

| Opcodes               | Count | Cause                                                                                           |
| --------------------- | ----- | ----------------------------------------------------------------------------------------------- |
| ALU, `0x85` to `0xDA` | 78    | BUG-001, BUG-006 and F20. A model with these three effects predicts all 86 ALU opcodes exactly. |
| Loads of `FR`         | 9     | The board stores all eight bits. Only bits 5 to 7 are flags.                                    |
| `shl`, `shr`          | 2     | BUG-006. Traced: `AC` first loads the stale opcode byte, then its shifted value.                |
| `inth`                | 1     | The simulator interface does not supply an interrupt code. Not a finding about the boards.      |

F20 is a fault of the simulator model, not of the boards. Correct boards would still show BUG-001 and BUG-006.

No network conflicts were reported in these runs. The check samples once per clock and does not cover short overlaps.

## Reproduction programs

Bytes start at address 0. "Observed" is the result of the microcode and Logisim at `776c4e7`, "Conventional" the value that a conventional definition would give. At `db00d5d` both BUG-008 programs give the conventional value.

| Program                                 | Shows                             | Observed               | Conventional      |
| --------------------------------------- | --------------------------------- | ---------------------- | ----------------- |
| `14 FF FE 54 5F DD`                     | BUG-010, `push ac`, `pop ac`      | `SP` = `0xFFFF`        | `0xFFFE`          |
| `03 05 DA 05 DD`                        | BUG-008, `cmpi 5` with `AC` = 5   | `FR` = `0x60`, `Z` = 0 | `Z` = 1           |
| `03 05 DA 04 DD`                        | BUG-008, `cmpi 4` with `AC` = 5   | `FR` = `0x80`, `Z` = 1 | `Z` = 0           |
| `11 01 00 BC C9 DD`                     | BUG-011, `X` = `0x0100` minus 1   | `X` = `0x01FF`         | `0x00FF`          |
| `11 01 02 BC C9 DD`                     | BUG-011, `X` = `0x0102` minus 1   | `X` = `0x0001`         | `0x0101`          |
| `6B 00 12 DD`                           | BUG-009, `jz 0x0012` with `Z` = 0 | Executes `00` and `12` | Continues at `DD` |
| Vector `12 34` at `0x1C10`, code `0x10` | BUG-012, interrupt entry          | `PC` = `0x1212`        | `0x1234`          |

End to end, `asm_toolchain/examples_asm/mul` (15 times 2) was assembled, linked and run on the reference model. At `776c4e7` it halts after 1,252 clocks with `ZH:ZL` = `0x03F1` instead of `0x001E`. At `db00d5d` it halts after 339 clocks with `0x001E`. In the emulator `ret` jumps to `0x0900` instead of `0x0009` and the program does not halt.

Logisim steps can be repeated with the bridge recipe in [logisim.md](../tooling/logisim.md). Emulator: `emulate emulator/instructions/table.csv program.bin 10 TRACE`.

## Tests of causes and proposed fixes

Run on 2026-12-30 at commit `776c4e7` on scratch copies. The repository contains none of these changes.

| Test                                         | Change in the copy                                                                    | Result                                                                                                              |
| -------------------------------------------- | ------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| Instruction register without latch (BUG-006) | `core_1` netlist: `U4.2` on `/~{InstructionReader}`, as on the manufactured board     | `03 2A 8B 05 DD` halts in the first `ldi` with `AC` = `0x2A`. The tracked netlist gives `0x2F`.                     |
| Interrupt enable (BUG-013)                   | `core_1` netlist: `U4.8`, `U4.9` on `/~{IntDisable}`, `U4.10` to `U3.2`               | The enable state holds until `intd` and again after `inte`                                                          |
| Interrupt constant (BUG-014)                 | As above, with an active request and without or with a 74LS245 for `0x1C` on `core_1` | Without it the data bus has no driver and the CPU does not enter `inth`. With it `IR` loads `0x1C` and `inth` runs. |
| Latched load strobes (BUG-006)               | A 74LS573 on `core_2`, `register_file_accum` and `alu_hub`, enabled by `~CLK`         | `shl` and `shr` correct. BUG-001 and F20 alone explain all 86 ALU opcodes.                                          |
| Control for the previous row                 | Tracked netlists, prediction without BUG-006                                          | 14 of 86 opcodes unexplained, so the test can detect the effect                                                     |
| Microcode proposals (BUG-008 to BUG-012)     | Scratch copy of `generate.py` with all five proposals, run on the reference model     | Every program below gives the conventional result. `mul` returns `0x001E` after 319 clocks.                         |
| 16-bit `X - Y` with `sub-yl`, `sbb-yh`       | As above                                                                              | 676 of 676 pairs correct. With the present microcode all 676 are wrong.                                             |
| `Z` and `C` after `cmpi`                     | As above                                                                              | 988 of 988 pairs correct. With the present microcode 112 are wrong.                                                 |

"Present microcode" means `776c4e7`. The microcode proposals were tested together, not one by one. They were not run in Logisim.

After the merge of `db00d5d` (BUG-008), all 222 opcodes were compared again between Logisim and the reference model with the new images, two states each, 19,494 clocks in total. There was no difference except the BUG-015 contention.

ROM history: the contents of `main.circ` were compared with images generated from the microcode of the same commit. They are identical at `84c7ac7`, `2f3b4f7`, `5fc4984`, `7c2ff91` and `e0c78b1`. `0f654ff` and later still contain the images of `e0c78b1`.

## Not covered

- Timing. Logisim uses unit delays and the netlist simulator uses its own tick delays, not datasheet values.
- A complete `inth` on the netlists with an interrupt code. The simulator holds `IntReq` low and supplies no code, so only patched copies were run.
- `Main` with its RAM and clock arrangement. RAM behaviour was represented by the test driver.
- Interaction of consecutive instructions beyond the first step of the next one, except in the short programs above.
