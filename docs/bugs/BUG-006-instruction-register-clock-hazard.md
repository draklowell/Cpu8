# BUG-006: Instruction register clock follows decoder glitches

| Field          | Value                                                                                               |
| -------------- | --------------------------------------------------------------------------------------------------- |
| Status         | Open                                                                                                |
| Severity       | High                                                                                                |
| Modules        | core_1                                                                                              |
| Parts and nets | U4 (74LS02) pin 2, DECODER1 (74LS154) pin 17, INSTRUCTION1 (74LS273) pin 11, `~{InstructionReader}` |
| Reported       | 2026-01-11, `f0b0a7a`                                                                               |
| Related        | [BUG-007](BUG-007-instruction-latch-miswired.md)                                                    |

## Affected components

| Component  | State        | Affected from          | Affected until         |
| ---------- | ------------ | ---------------------- | ---------------------- |
| Logisim    | Not affected |                        |                        |
| Schematics | Fixed        | `5944153` (2025-11-07) | `f0b0a7a` (2026-01-11) |
| PCB        | Affected     | `5944153` (2025-11-07) |                        |

The Logisim instruction register has a separate enable input and an ungated clock. The schematic fix was correct in `f0b0a7a`, but the later chip replacement introduced BUG-007.

## Description

U4 creates the instruction register clock as NOR of `~{InstructionReader}` and `~{Clk}`. The first signal comes directly from DECODER1, whose inputs come from the microcode ROMs. It can change or glitch while CLK is high. Each such change passes through U4 and can clock INSTRUCTION1.

## Impact

- INSTRUCTION1 can load an unrelated bus value or load at the wrong time. The CPU then executes a wrong opcode.
- The failure depends on ROM and decoder delays, so it can vary with clock speed, temperature and chip choice.

## Fix

### Logisim

Not required.

### Schematics

Fixed in `f0b0a7a` by adding latch U5 (74LS573). The latch is transparent while CLK is low and holds the enable while CLK is high.

| Pin                                               | Connection                                               |
| ------------------------------------------------- | -------------------------------------------------------- |
| U5.2 (D0)                                         | `~{InstructionReader}`                                   |
| U5.19 (Q0)                                        | U4.2, which was disconnected from `~{InstructionReader}` |
| U5.11 (LE)                                        | `~{Clk}`                                                 |
| U5.1 (`/OE`), U5.3 to U5.9 (unused inputs), U5.10 | GND                                                      |
| U5.20                                             | VCC                                                      |

Do not copy the wiring after `70c3eae`. See BUG-007.

### PCB

Not fixed. The layout has no footprint for U5.

### Physical board rework

Not recorded. Untested proposal: bend U4 pin 2 out of its socket, leave DECODER1 pin 17 and BC1 pin A29 connected, and add a 74LS573 wired as above. For a 74LS373, use the pin table in BUG-007. The chips are not pin compatible.

## Workaround

None verified.

## Verification

- The layout and gerbers at `61b65db` connect DECODER1.17, BC1.A29 and U4.2, and contain no U5.
- The fix commit describes a timing issue. The glitch mechanism was derived from the circuit and was not measured.
