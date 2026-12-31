# BUG-006: Gated register clocks load stale bus values

| Field          | Value                                                                                                                                                                                     |
| -------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Status         | Open                                                                                                                                                                                      |
| Severity       | High                                                                                                                                                                                      |
| Modules        | core_1, core_2, register_file_accum, alu_hub                                                                                                                                              |
| Parts and nets | Ten register clocks and their 74LS02 gates, listed below                                                                                                                                  |
| Reported       | 2026-01-11, `f0b0a7a`, for the instruction register. Extended on 2026-12-30 to all registers with the same circuit.                                                                       |
| Related        | [BUG-005](BUG-005-pulse-polarity-and-edge.md), [BUG-007](BUG-007-instruction-latch-miswired.md), [BUG-011](BUG-011-inverted-borrow.md), [BUG-024](BUG-024-ungated-memory-write-strobe.md) |

## Affected components

| Component  | State    | Affected from          | Affected until |
| ---------- | -------- | ---------------------- | -------------- |
| Logisim    | Affected | `2f3b4f7` (2025-10-05) |                |
| Schematics | Affected | `c406019` (2025-10-23) |                |
| PCB        | Affected | `0908338` (2025-11-02) |                |

The first version of this report covered only the instruction register and listed the schematics as fixed in `f0b0a7a` and Logisim as not affected. That commit fixes one of ten identical circuits, so it is a partial fix. The other nine were found with the netlist simulator.

In Logisim only `ArgumentRegister` has a gated clock. It loads early there too, but no instruction result changed in any test. All other Logisim registers, including the instruction register, have an ungated clock and a separate enable input. `2f3b4f7` is the earliest revision checked for this circuit.

| Board               | First schematic with this gating                                   | First layout |
| ------------------- | ------------------------------------------------------------------ | ------------ |
| alu_hub             | `c406019` in `schematics/alu`                                      | `0908338`    |
| core_1              | `5944153`                                                          | `5944153`    |
| core_2              | `5e0c075` in the older `core_1`                                    | `f13af86`    |
| register_file_accum | `5e0c075` and `505bfbb` in the older register file and accumulator | `2a46436`    |

The older `schematics/register_file` (`189a727`) gated with the opposite clock phase and was not evaluated.

## Description

Each register clock is the AND of CLK and a load strobe, made by a 74LS02 from `~CLK` and the active-low strobe:

| Register      | Clock pin                  | Gate output  | Strobe input                                             |
| ------------- | -------------------------- | ------------ | -------------------------------------------------------- |
| Instruction   | core_1 INSTRUCTION1.11     | core_1 U4.1  | U4.2, `~{InstructionReader}` from DECODER1.17            |
| `FR`          | core_2 U2.11               | core_2 U3.10 | U3.9, from `~{LOAD_FR}` (U1.3) and `~{UPDATE_FR}` (U1.5) |
| `ZH`          | register_file_accum ZH1.11 | U1.1         | U1.2, `~{LZH}`                                           |
| `XH`          | register_file_accum XH1.11 | U1.4         | U1.5, `~{LXH}`                                           |
| `YH`          | register_file_accum YH1.11 | U1.10        | U1.8, `~{LYH}`                                           |
| `YL`          | register_file_accum YL1.11 | U1.13        | U1.11, `~{LYL}`                                          |
| `ZL`          | register_file_accum ZL1.11 | U2.1         | U2.2, `~{LZL}`                                           |
| `AC`          | register_file_accum XL1.11 | U3.1         | U3.2, `LAC`                                              |
| Argument high | alu_hub U1.11              | U3.1         | U3.2, `~{LARGH}`                                         |
| Argument low  | alu_hub U6.11              | U3.4         | U3.5, `~{LARGL}`                                         |

The strobes come from the microcode ROMs through decoders. The step counter advances on the same rising CLK edge that clocks the registers. The strobe of the next step therefore arrives while CLK is still high, opens the gate and creates an extra rising edge. The register loads the present bus value half a cycle early and loads again at the correct edge.

Glitches of the ROM and decoder outputs while CLK is high pass through the gates in the same way.

The 74193 counters of `PC`, `SP` and the address register are not gated like this. Their load inputs use `PULSE` (BUG-005), and their count inputs are blocked while CLK is high.

## Impact

- **Instruction register:** it loads the bus before memory drives the new opcode. The CPU continues at the same step of a different instruction, so programs fail at once.
- **`shl` and `shr`** (0xDB, 0xDC): they shift the previous bus value, normally their own opcode.
- **`adc`, `sbb`, `icc` and `dcb`** (0xA8 to 0xB5, 0xC2 to 0xCD): `FR` loads early, the microcode ROMs see the new carry flag, and the carry input changes during the operation.
- **Other loads** survive, because the second load is correct.
- **Glitches** could clock unrelated registers. This was derived from the circuit and not observed.

The early load needs a ROM and decoder delay shorter than the CLK high time. If the delay is longer, only glitches remain. The failure can therefore vary with clock speed, duty cycle, temperature and chip choice.

## Fix

### Logisim

Not required for correct results. Proposal: give `ArgumentRegister` an enable input and an ungated clock like the other registers.

### Schematics

Partly fixed. `f0b0a7a` (2026-01-11) added latch U5 (74LS573) on core_1. The latch is transparent while CLK is low and holds the enable while CLK is high.

| Pin                                               | Connection                                               |
| ------------------------------------------------- | -------------------------------------------------------- |
| U5.2 (D0)                                         | `~{InstructionReader}`                                   |
| U5.19 (Q0)                                        | U4.2, which was disconnected from `~{InstructionReader}` |
| U5.11 (LE)                                        | `~{Clk}`                                                 |
| U5.1 (`/OE`), U5.3 to U5.9 (unused inputs), U5.10 | GND                                                      |
| U5.20                                             | VCC                                                      |

Do not copy the wiring after `70c3eae`. See BUG-007.

The other boards are not fixed. Proposal: add one 74LS573 per board in the same way. It latches `~{LOAD_FR}` and `~{UPDATE_FR}` on core_2, six strobes on register_file_accum and two on alu_hub.

### PCB

Not fixed. The layouts have no footprints for the latches.

### Physical board rework

Not recorded. In many captures of 2026-01-16 and 2026-01-19 the instruction register enable changes only at the rising `~CLK` edge, as behind such a latch. Captures of 2026-01-20 and 2026-01-21 do not show this. A latch was probably fitted at times.

Untested proposal for core_1: bend U4 pin 2 out of its socket, leave DECODER1 pin 17 and BC1 pin A29 connected, and add a 74LS573 wired as above. For a 74LS373, use the pin table in BUG-007. The chips are not pin compatible. For the other boards, bend out the strobe input pins of the table above and add a latch in the same way. On core_2 use U1 pins 3 and 5 instead of U3 pin 9.

## Workaround

None verified for the instruction register. For the other registers:

- `add-ac` replaces `shl` but changes the flags. There is no direct replacement for `shr`.
- Replace `adc`, `sbb`, `icc` and `dcb` with a branch on the carry flag and `inc` or `dec`.

## Verification

- The gates were read from the layouts, the gerbers at `61b65db` and the netlists at `969ca3d`. The manufactured core_1 connects DECODER1.17, BC1.A29 and U4.2, and contains no U5.
- **Instruction register:** a scratch copy of the core_1 netlist with U4.2 on `~{InstructionReader}`, as on the board, was simulated. Program `03 2A 8B 05 DD` loads opcode 0x00 at step 5 of the first `ldi` and halts there with `AC` = 0x2A. With the latch of `f0b0a7a` it ends with 0x2F.
- **`shl`:** step 0 loads `AC` with 0xDB during the high phase and with 0xB6 at the next edge.
- **ALU:** early loading, BUG-001 and the known carry fault of the simulator together predict the results of all 86 ALU opcodes. Without early loading, 14 opcodes remain unexplained.
- **Proposed latches:** with latches added in a scratch copy of the netlists, `shl` and `shr` are correct, and BUG-001 and the simulator fault alone explain all 86 ALU opcodes.
- The simulator uses its own tick delays, not datasheet values. The effect was not measured on a real board. In a capture of 2026-01-19, `inc-ac` returned 0x74 for 0x64. This bug does not explain that value.
