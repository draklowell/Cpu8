# Datapath and control signals

Reconstructed from the nets of [main.circ](../../logisim/main.circ) and checked against [compiler.py](../../microcode/compiler.py) and [components.py](../../microcode/components.py) on 2026-12-30 at commit `969ca3d`. See [cpu.md](cpu.md) for the overview.

## Naming

- Logisim uses `XFromD` for "X loads from the bus" and `XToD` for "X drives the bus".
- Microcode uses `bus_reader` for the component that loads and `bus_writer` for the component that drives.
- Board nets use `L` (load) and `R` (read, meaning drive), usually active low.

## External signals of circuit `CPU`

| Signal              | Dir     | Width | Active | Function                                             |
| ------------------- | ------- | ----- | ------ | ---------------------------------------------------- |
| `Clk`               | in      | 1     | rising | Clock                                                |
| `NotReset`          | in      | 1     | low    | Asynchronous reset                                   |
| `NotWait`           | in      | 1     | low    | Holds the step counter                               |
| `Irq`               | in      | 1     | high   | Interrupt request, level                             |
| `DataIn`, `DataOut` | in, out | 8     | -      | External data. `DataOut` floats without `MW`.        |
| `Address`           | out     | 16    | -      | Address register, always driven                      |
| `MR`, `MW`          | out     | 1     | high   | Memory read and write                                |
| `IntAck`            | out     | 1     | high   | The device must drive its interrupt code on `DataIn` |
| `NotHalt`           | out     | 1     | low    | Halted                                               |

On the boards `MR`, `MW` and `IntAck` are active low (`N_MEMREAD`, `N_MEMWRITE`, `N_INTACK` in the simulator interface).

## Bus codes

`FromD[5]` and `ToD[5]` go to two 5 to 32 decoders. One decoder output is active at a time, so the drivers cannot overlap by design. All 222 opcodes were checked in every flag, interrupt and step context: no microinstruction loads without a driver, and none selects memory as both source and target.

| Code   | Drives the bus (`ToD`)      | Loads from the bus (`FromD`) |
| ------ | --------------------------- | ---------------------------- |
| `0x00` | None                        | None                         |
| `0x01` | Memory (`MR`)               | Memory (`MW`)                |
| `0x02` | `SP` high                   | `SP` high                    |
| `0x03` | `SP` low                    | `SP` low                     |
| `0x04` | `PC` high                   | `PC` high                    |
| `0x05` | `PC` low                    | `PC` low                     |
| `0x06` | `ARG` high                  | `ARG` high                   |
| `0x07` | `ARG` low                   | `ARG` low                    |
| `0x08` | `AC`, optionally shifted    | `AC`                         |
| `0x09` | `XH`                        | `XH`                         |
| `0x0A` | `YL`                        | `YL`                         |
| `0x0B` | `YH`                        | `YH`                         |
| `0x0C` | `ZL`                        | `ZL`                         |
| `0x0D` | `ZH`                        | `ZH`                         |
| `0x0E` | `FR`                        | `FR`                         |
| `0x0F` | Constant `0x1C` (`CnstToD`) | `IR`                         |
| `0x10` | ALU result (`ALUEnable`)    | Address high                 |
| `0x11` | Interrupt code (`IntAck`)   | Address low                  |

## Control store

Address: opcode in bits 0 to 7, sign 8, inverted carry 9, zero 10, step 11 to 14, inverted interrupt 15.

Polarity below is that of the generated images. Logisim inverts most signals behind the ROM, hence names such as `NotPCInc` at its outputs.

| Bit | Image 0          | Image 1          | Image 2               | Image 3                |
| --- | ---------------- | ---------------- | --------------------- | ---------------------- |
| 0   | Load code bit 2  | Drive code bit 3 | `SP` decrement        | Interrupt enable, low  |
| 1   | Load code bit 1  | Drive code bit 2 | ALU select 3          | Interrupt disable, low |
| 2   | Load code bit 0  | Drive code bit 1 | ALU select 2          | Address decrement      |
| 3   | Drive code bit 0 | ALU select 1     | Drive code bit 4, low | Address increment      |
| 4   | Flag update, low | ALU select 0     | Load code bit 4, low  | Unused                 |
| 5   | ALU carry, low   | `PC` increment   | Shift right           | Unused                 |
| 6   | ALU mode         | Halt, low        | Shift left            | Unused                 |
| 7   | Load code bit 3  | Step clear, low  | `SP` increment        | Unused                 |

The two bits marked "code bit 4, low" are active high in the ROM contents of `main.circ`, because its decoders need that polarity. Commit `a1e18f0` (2026-01-10) inverted them in the generator for the board decoders. The difference is intentional.

To load a generated image into Logisim, invert bits 3 and 4 of image 2 (`rom2.bin` XOR `0x18` for every byte). Images 0, 1 and 3 need no change. For all 21,072 addresses defined at `4e8bee4` this reproduces the present ROM contents exactly. Unused addresses differ, because the present contents predate the halt filler (BUG-016). A converted set of images from `db00d5d` ran in Logisim for opcodes `0xC8` to `0xFF` without a difference.

## ALU

- A = `ARG` high, B = `ARG` low, active-high data 74181 convention. `Sel` and `Mode` go to both slices.
- `ALUCarry` is active low: 0 adds one. The carry out of the low slice feeds the high slice. The final `Cn+4` is the inverted carry flag.
- `FlagsOut[0]` = result bit 7, `[1]` = `Cn+4`, `[2]` = result is zero.
- Outputs float when the ALU is not selected.
- `Cn+4` is not blocked in logic mode. Logic instructions therefore set the carry flag from the internal carry chain. See [isa.md](isa.md#flags).

## Flag register

| Bit    | Flag                                                            | Control store bit | Board net |
| ------ | --------------------------------------------------------------- | ----------------- | --------- |
| 5      | Sign                                                            | 8                 | `STATE8`  |
| 6      | Inverted carry                                                  | 9                 | `STATE9`  |
| 7      | Zero                                                            | 10                | `STATE10` |
| 0 to 4 | See [cpu.md](cpu.md#differences-between-logisim-and-the-boards) | None              | None      |

`FR` loads from the ALU when flag update is active, or from the bus with code `0x0E`. No microinstruction does both.

## Common microinstruction sequences

| Sequence        | Cycles | Steps                                                                                             |
| --------------- | ------ | ------------------------------------------------------------------------------------------------- |
| Fetch           | 3      | AH from PCH. AL from PCL. `IR` from memory, `PC`+1, clear step.                                   |
| Interrupt entry | 1      | `IR` from the constant, clear step. Replaces the fetch.                                           |
| Read byte       | 3      | AH from PCH. AL from PCL. Target from memory, `PC`+1, address+1.                                  |
| Read word       | 4      | Read byte into the high part. Low part from memory, `PC`+1.                                       |
| Push byte       | 3      | AH from SPH. AL from SPL. Memory from source, `SP`-1, address-1.                                  |
| Push word       | 4      | Push the low byte. Memory from the high byte, `SP`-1.                                             |
| Pop byte        | 4      | `SP`+1. AH from SPH. AL from SPL. Target from memory.                                             |
| Pop word        | 5      | `SP`+1. AH from SPH. AL from SPL. High part from memory, `SP`+1, address+1. Low part from memory. |

Before `ba3d454`, "pop byte" incremented `SP` twice (BUG-010).

## Clock gating on the boards

Traced in the tracked netlists and present in the Gerbers of `61b65db`:

- `FR`: clock = `CLK` and (load or update), `core_2` `U3`, `U1`.
- `AC` and register file: clock = `CLK` and load, `register_file_accum` `U1` to `U3`.
- `ARG`: clock = `CLK` and load, `alu_hub` `U3`.
- `PC`, `SP`, address: 74193 count and load inputs, gated by `~CLK` and `PULSE`.

The step counter advances on the same rising `CLK` edge, so the next load signal opens the gate during the high phase of the same cycle. Consequence in BUG-006.
