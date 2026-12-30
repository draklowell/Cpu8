# Known CPU bugs

Each bug has its own report. Check this table before debugging the CPU, changing the design or ordering boards. The [cpu-bugs skill](../../.claude/skills/cpu-bugs/SKILL.md) describes how to add and update reports.

The fabricated boards match the gerbers in commit `61b65db` (2025-11-20). The PCB column describes the layouts and these boards without hand modifications. No layout has changed since that commit.

| ID                                                      | Bug                                           | Modules                                      | Severity | Status | Logisim            | Schematics         | PCB          | Microcode          |
| ------------------------------------------------------- | --------------------------------------------- | -------------------------------------------- | -------- | ------ | ------------------ | ------------------ | ------------ | ------------------ |
| [BUG-001](BUG-001-zero-flag-detection.md)               | Zero flag is wrong for 208 of 256 ALU results | alu_hub                                      | High     | Open   | Not affected       | Affected           | Affected     | Not affected       |
| [BUG-002](BUG-002-microcode-rom-write-enable.md)        | Microcode ROM `/WE` is tied to GND            | core_2, core_3                               | Critical | Open   | Not affected       | Fixed in `4e932b4` | Affected     | Not affected       |
| [BUG-003](BUG-003-alu-operand-nibbles.md)               | ALU operand nibbles are crossed               | alu_hub                                      | High     | Open   | Not affected       | Fixed in `4e932b4` | Affected     | Not affected       |
| [BUG-004](BUG-004-interface-d5-d6-short.md)             | External D5 and D6 share `BUS5`               | interface                                    | High     | Open   | Not affected       | Fixed in `3e2a521` | Affected     | Not affected       |
| [BUG-005](BUG-005-pulse-polarity-and-edge.md)           | `PULSE` has the wrong polarity and clock edge | core_2                                       | High     | Open   | Not affected       | Fixed in `67c8b89` | Affected     | Not affected       |
| [BUG-006](BUG-006-instruction-register-clock-hazard.md) | Gated register clocks load stale bus values   | core_1, core_2, register_file_accum, alu_hub | High     | Open   | Affected           | Affected           | Affected     | Not affected       |
| [BUG-007](BUG-007-instruction-latch-miswired.md)        | 74LS373 instruction latch is wired backwards  | core_1                                       | Critical | Open   | Not affected       | Affected           | Not affected | Not affected       |
| [BUG-008](BUG-008-cmp-carry-input.md)                   | `cmp` computes A - B - 1                      | Microcode                                    | High     | Fixed  | Fixed in `db00d5d` | Not affected       | Not affected | Fixed in `db00d5d` |
| [BUG-009](BUG-009-untaken-branch-operand.md)            | Untaken jumps and calls execute their operand | Microcode                                    | High     | Fixed  | Fixed in `4e8bee4` | Not affected       | Not affected | Fixed in `4e8bee4` |
| [BUG-010](BUG-010-byte-pop-stack-pointer.md)            | Byte `pop` adds 2 to `SP`                     | Microcode                                    | High     | Open   | Affected           | Not affected       | Not affected | Affected           |
| [BUG-011](BUG-011-inverted-borrow.md)                   | `sbb` and `dcb` invert the borrow             | Microcode                                    | High     | Open   | Affected           | Not affected       | Not affected | Affected           |
| [BUG-012](BUG-012-interrupt-vector-address.md)          | Interrupt entry reads one vector byte twice   | Microcode                                    | High     | Open   | Affected           | Not affected       | Not affected | Affected           |
| [BUG-013](BUG-013-interrupt-enable-flip-flop.md)        | Interrupt enable lasts one clock              | core_1                                       | High     | Open   | Not affected       | Affected           | Affected     | Not affected       |
| [BUG-014](BUG-014-interrupt-constant-not-driven.md)     | No board drives the interrupt constant 0x1C   | core_1                                       | High     | Open   | Not affected       | Affected           | Affected     | Not affected       |
| [BUG-015](BUG-015-logisim-flag-register-contention.md)  | Flag register constant drives against the bus | Logisim                                      | Medium   | Open   | Affected           | Not affected       | Not affected | Not affected       |
| [BUG-016](BUG-016-logisim-undefined-opcodes.md)         | Undefined opcodes corrupt `FR`                | Logisim                                      | Low      | Open   | Affected           | Not affected       | Not affected | Fixed in `890f3f4` |
| [BUG-017](BUG-017-program-counter-open-down-input.md)   | Program counter count-down input is open      | program_counter                              | Low      | Open   | Not affected       | Affected           | Affected     | Not affected       |
| [BUG-018](BUG-018-logisim-flags-input-pin.md)           | Flags input pin drives against the bus        | Logisim                                      | Medium   | Open   | Affected           | Not affected       | Not affected | Not affected       |
| [BUG-019](BUG-019-logisim-interrupt-mask-reset.md)      | Reset does not enable interrupts              | Logisim                                      | Medium   | Open   | Affected           | Not affected       | Not affected | Not affected       |

A bug is open while at least one component is affected.

| Severity | Meaning                                                        |
| -------- | -------------------------------------------------------------- |
| Critical | The CPU cannot run, or hardware or ROM contents can be damaged |
| High     | Instructions, data or flags are wrong                          |
| Medium   | Limited function is lost and a practical workaround exists     |
| Low      | No functional effect                                           |

The registry does not cover faults that exist only in the emulator or the netlist simulator. They are listed in [software-models.md](../software-models.md), because they affect how test results must be read.
