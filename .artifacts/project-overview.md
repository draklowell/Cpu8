# Project overview

Verified on 2026-12-30 at commit `969ca3d` unless marked otherwise.

## Architecture

CPU8/16 is an 8-bit CPU with 16-bit addressing, built from 74-series logic on separate boards joined by a backplane.

- An 8-bit data bus connects all registers. Memory has a 16-bit address space. 16-bit values are big endian in machine code.
- Registers: `AC`, `XH`, `YH`, `YL`, `ZH`, `ZL`, a flag register, `SP`, `PC`, and the internal instruction, argument and address registers. `X`, `Y` and `Z` are pairs. `AC` is the low byte of `X`.
- The ALU uses two cascaded 74181 slices. Flags are sign, inverted carry and zero.
- Control is microcoded. The 16-bit control store address is opcode (bits 0 to 7), sign (8), inverted carry (9), zero (10), step (11 to 14) and inverted interrupt (15). Four 64 KiB images hold the control word. Details are in [datapath-control.md](architecture/datapath-control.md). Hardware splits each into two 32 KiB EEPROMs, giving `TABLE1` to `TABLE8`. See [compiler.py](../microcode/compiler.py).
- Every instruction ends with a fetch of the next opcode. A program therefore starts with three fetch cycles under opcode `0x00` after reset.
- 222 opcodes are defined, `0x00` to `0xDD`. `hlt` is `0xDD`. Unassigned addresses contain the halt control word.

## Repository map

| Path             | Contents                                                                                                                                                                            |
| ---------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `logisim/`       | `main.circ` is the complete CPU model with 13 circuits. `dragonfly.circ` is an incomplete backplane-level sketch. `7400lib.circ` is a Logisim 2.7.1 library that neither file uses. |
| `schematics/`    | One KiCad project per board, all in KiCad 9 file format. `cpu816symbols.kicad_sym` holds custom symbols.                                                                            |
| `gerbers/`       | Manufacturing outputs.                                                                                                                                                              |
| `microcode/`     | Python microcode compiler. The de facto ISA definition.                                                                                                                             |
| `simulator/`     | Python simulator of the real boards, driven by CADSTAR netlists exported from KiCad. Includes a debugger and VCD output.                                                            |
| `emulator/`      | C++ instruction-level emulator.                                                                                                                                                     |
| `asm_toolchain/` | C++ assembler, linker and object dumper.                                                                                                                                            |
| `dragonfly/`     | `doctor` and `inspect` CLI. See [DEVELOPMENT.md](../DEVELOPMENT.md) and [inspection.md](../docs/inspection.md).                                                                     |
| `periphery/`     | Arduino sketches, a ROM writer, logs and captures from physical board tests.                                                                                                        |

## Boards

| Schematic                                 | Simulator prefix | Function (from names and simulator use)      |
| ----------------------------------------- | ---------------- | -------------------------------------------- |
| `alu_hub/alu_hub`                         | `ALU`            | ALU, argument and flag logic                 |
| `core_1/core_1`                           | `C1`             | Instruction register, load and read decoders |
| `core_2/core_2`                           | `C2`             | Step and control logic, `TABLE7`, `TABLE8`   |
| `core_3/core_3`                           | `C3`             | `TABLE1` to `TABLE6`                         |
| `interface/interface`                     | `I`              | Address register and external bus            |
| `program_counter/pc`                      | `PC`             | Program counter                              |
| `stack_pointer/step_counter`              | `SP`             | Stack pointer, despite the file name         |
| `register_file_accum/register_file_accum` | `REG`            | Accumulator and register file                |
| `backplane/backplane`                     | none             | Eight module slots                           |

`showcase.kicad_sch` is empty. `base_module` has a board without a schematic. All schematics are flat.

## Data flow

```text
microcode/generate.py -> microcode/bin/{rom,table}*.bin -> simulator, EEPROMs
                                    \-> ROM contents embedded in logisim/main.circ (manual copy)
schematics/*.kicad_sch -> make netlists -> simulator/netlists/*.frp -> simulator, dragonfly inspect
table.csv (copies in emulator/ and asm_toolchain/) -> emulator, assembler
assembler + linker -> ROM image -> emulator, simulator, physical memory
```

The manual copy into Logisim and the duplicated `table.csv` files have no automated consistency check.

## Baseline

| Check                     | Result                                                                                                          |
| ------------------------- | --------------------------------------------------------------------------------------------------------------- |
| `make microcode`          | Pass                                                                                                            |
| `make build`              | Pass with AppleClang 21                                                                                         |
| `pytest`                  | 286 passed, run as separate parts                                                                               |
| `uv run dragonfly doctor` | Exit 0                                                                                                          |
| `make -k check`           | Fails before this work: 78 Ruff errors, ty errors, 30 unformatted Python files and 6 unformatted Markdown files |

## Missing documentation

- No approved ISA specification. [isa.md](architecture/isa.md) is a reconstruction.
- No backplane pin map, clock or reset timing specification, or power budget.
- `schematics/DOCUMENTATION.md` contains only the meaning of `STATE8` to `STATE10`.
- No record of the reworks applied to the manufactured boards. The ordered revision is `61b65db`, see [hardware-revisions.md](hardware-revisions.md).
- The component spreadsheet linked from the README is external and was not read.
