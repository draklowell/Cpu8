# BUG-014: No board drives the interrupt constant

| Field          | Value                                                                                                                                                  |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Status         | Open                                                                                                                                                   |
| Severity       | High                                                                                                                                                   |
| Modules        | core_1                                                                                                                                                 |
| Parts and nets | DECODER3 (74LS154) pin 17, BC1 pin B29, `~{ConstantWriter}`, `~{RCONST}`                                                                               |
| Reported       | 2026-12-30, found while auditing the interrupt path                                                                                                    |
| Related        | [BUG-012](BUG-012-interrupt-vector-address.md), [BUG-013](BUG-013-interrupt-enable-flip-flop.md), [BUG-025](BUG-025-unsynchronized-external-inputs.md) |

## Affected components

| Component  | State        | Affected from          | Affected until |
| ---------- | ------------ | ---------------------- | -------------- |
| Logisim    | Not affected |                        |                |
| Schematics | Affected     | `5944153` (2025-11-07) |                |
| PCB        | Affected     | `5944153` (2025-11-07) |                |

Logisim circuit `CPU` has a constant 0x1C with a bus buffer enabled by `CnstToD`. On the boards the enable signal exists since `5944153`, but no part uses it. The older `main_hub` schematic also has the label `~{ConstantWriter}`. Whether it had a driver was not checked.

## Description

Interrupt entry needs the value 0x1C on the data bus twice. The accepted request loads it into the instruction register as the opcode of `inth`. Later `inth` loads it into the high byte of the address register to form the vector address.

core_1 decodes the request for this value at DECODER3 pin 17 and sends it to BC1 pin B29. The backplane connects B29 of all eight slots as `~{RCONST}`. On the other seven modules this pin is unconnected. No buffer places 0x1C on the bus, so the bus floats in both steps. The backplane has eight slots for eight modules, so no slot is free for a missing board.

## Impact

- An accepted interrupt loads an unpredictable opcode. The CPU does not enter `inth`. The failure is constant, but the value depends on the floating bus.
- Executing opcode 0x1C from memory reaches `inth`, but reads the vector from an undefined page.
- Programs without interrupts are not affected.
- This bug hides BUG-012 on boards with old ROM contents. BUG-013 in turn prevents most requests from being accepted.

## Fix

### Logisim

Not required.

### Schematics

Not fixed. Proposal: add one 74LS245 on core_1.

| 74LS245 pin                        | Connection                        |
| ---------------------------------- | --------------------------------- |
| 1 (DIR), 20                        | VCC                               |
| 10                                 | GND                               |
| 19 (`/OE`)                         | `~{ConstantWriter}` (DECODER3.17) |
| 4, 5, 6 (A2, A3, A4)               | VCC                               |
| 2, 3, 7, 8, 9 (A0, A1, A5, A6, A7) | GND                               |
| 18 to 11 (B0 to B7)                | Data bus bits 0 to 7              |

### PCB

Not fixed. The layout needs the same part.

### Physical board rework

Not recorded. Untested proposal: add the 74LS245 above to core_1. All its signals are available at DECODER3 pin 17 and at the data inputs of INSTRUCTION1.

## Workaround

None for interrupts. Keep interrupts disabled with `intd` or leave the request input inactive.

## Verification

- `~{ConstantWriter}` connects only DECODER3.17 and BC1.B29 in the core_1 gerbers at `61b65db`. The gerbers of the other seven modules name B29 as unconnected, and the backplane connects it only between the slots. The tracked netlists agree.
- In a scratch copy of the netlist simulator with an active request and the BUG-013 proposal, all eight data lines have no driver when the constant is selected. The simulator reads the floating bus as 0x00. The CPU then restarts `nop` in every clock and does not advance.
- With the proposed 74LS245 in the same copy, the instruction register loads 0x1C and the steps of `inth` run.
- The value on real hardware is unknown. Nothing was measured.
