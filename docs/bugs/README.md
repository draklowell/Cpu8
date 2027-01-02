# Known CPU bugs

Each bug has its own report. Check this table before debugging the CPU, changing the design or ordering boards. The [cpu-bugs skill](../../.claude/skills/cpu-bugs/SKILL.md) describes how to add and update reports.

The fabricated boards match the gerbers in commit `61b65db` (2025-11-20). The PCB column describes the layouts and these boards without hand modifications. No layout has changed since that commit.

| ID                                                      | Bug                                                    | Modules                                      | Severity | Status | Logisim            | Schematics         | PCB          | Microcode          |
| ------------------------------------------------------- | ------------------------------------------------------ | -------------------------------------------- | -------- | ------ | ------------------ | ------------------ | ------------ | ------------------ |
| [BUG-001](BUG-001-zero-flag-detection.md)               | Zero flag is wrong for 208 of 256 ALU results          | alu_hub                                      | High     | Open   | Not affected       | Affected           | Affected     | Not affected       |
| [BUG-002](BUG-002-microcode-rom-write-enable.md)        | Microcode ROM `/WE` is tied to GND                     | core_2, core_3                               | Critical | Open   | Not affected       | Fixed in `4e932b4` | Affected     | Not affected       |
| [BUG-003](BUG-003-alu-operand-nibbles.md)               | ALU operand nibbles are crossed                        | alu_hub                                      | High     | Open   | Not affected       | Fixed in `4e932b4` | Affected     | Not affected       |
| [BUG-004](BUG-004-interface-d5-d6-short.md)             | External D5 and D6 share `BUS5`                        | interface                                    | High     | Open   | Not affected       | Fixed in `3e2a521` | Affected     | Not affected       |
| [BUG-005](BUG-005-pulse-polarity-and-edge.md)           | `PULSE` has the wrong polarity and clock edge          | core_2                                       | High     | Open   | Not affected       | Fixed in `67c8b89` | Affected     | Not affected       |
| [BUG-006](BUG-006-instruction-register-clock-hazard.md) | Gated register clocks load stale bus values            | core_1, core_2, register_file_accum, alu_hub | High     | Open   | Affected           | Affected           | Affected     | Not affected       |
| [BUG-007](BUG-007-instruction-latch-miswired.md)        | 74LS373 instruction latch is wired backwards           | core_1                                       | Critical | Open   | Not affected       | Affected           | Not affected | Not affected       |
| [BUG-008](BUG-008-cmp-carry-input.md)                   | `cmp` computes A - B - 1                               | Microcode                                    | High     | Fixed  | Fixed in `db00d5d` | Not affected       | Not affected | Fixed in `db00d5d` |
| [BUG-009](BUG-009-untaken-branch-operand.md)            | Untaken jumps and calls execute their operand          | Microcode                                    | High     | Fixed  | Fixed in `4e8bee4` | Not affected       | Not affected | Fixed in `4e8bee4` |
| [BUG-010](BUG-010-byte-pop-stack-pointer.md)            | Byte `pop` adds 2 to `SP`                              | Microcode                                    | High     | Fixed  | Fixed in `ba3d454` | Not affected       | Not affected | Fixed in `ba3d454` |
| [BUG-011](BUG-011-inverted-borrow.md)                   | `sbb` and `dcb` invert the borrow                      | Microcode                                    | High     | Fixed  | Fixed in `fa98859` | Not affected       | Not affected | Fixed in `fa98859` |
| [BUG-012](BUG-012-interrupt-vector-address.md)          | Interrupt entry reads one vector byte twice            | Microcode                                    | High     | Fixed  | Fixed in `5decbf2` | Not affected       | Not affected | Fixed in `5decbf2` |
| [BUG-013](BUG-013-interrupt-enable-flip-flop.md)        | Interrupt enable lasts one clock                       | core_1                                       | High     | Open   | Not affected       | Affected           | Affected     | Not affected       |
| [BUG-014](BUG-014-interrupt-constant-not-driven.md)     | No board drives the interrupt constant 0x1C            | core_1                                       | High     | Open   | Not affected       | Affected           | Affected     | Not affected       |
| [BUG-015](BUG-015-logisim-flag-register-contention.md)  | Flag register constant drives against the bus          | Logisim                                      | Medium   | Fixed  | Fixed in `0ac42d8` | Not affected       | Not affected | Not affected       |
| [BUG-016](BUG-016-logisim-undefined-opcodes.md)         | Undefined opcodes corrupt `FR`                         | Logisim                                      | Low      | Fixed  | Fixed in `d373582` | Not affected       | Not affected | Fixed in `890f3f4` |
| [BUG-017](BUG-017-program-counter-open-down-input.md)   | Program counter count-down input is open               | program_counter                              | High     | Open   | Not affected       | Affected           | Affected     | Not affected       |
| [BUG-020](BUG-020-pulse-gate-delay-width.md)            | `PULSE` width depends on gate delays                   | core_2                                       | High     | Open   | Not affected       | Affected           | Affected     | Not affected       |
| [BUG-021](BUG-021-clock-input-conditioning.md)          | One clock edge advances the step counter several times | core_2, interface, backplane                 | High     | Open   | Not affected       | Affected           | Affected     | Not affected       |
| [BUG-022](BUG-022-hc-inputs-on-ls-levels.md)            | 74HC inputs are driven with LS logic levels            | program_counter, stack_pointer               | High     | Open   | Not affected       | Affected           | Affected     | Not affected       |
| [BUG-023](BUG-023-alu-select-overload.md)               | EEPROM outputs overloaded by the ALU select inputs     | core_3, alu_hub                              | Medium   | Open   | Not affected       | Affected           | Affected     | Not affected       |
| [BUG-024](BUG-024-ungated-memory-write-strobe.md)       | Memory write strobe is not gated by the clock          | core_1, interface                            | High     | Open   | Not affected       | Affected           | Affected     | Not affected       |
| [BUG-025](BUG-025-unsynchronized-external-inputs.md)    | IRQ and WAIT are used without synchronization          | core_1, core_2, core_3, interface            | High     | Open   | Not affected       | Affected           | Affected     | Not affected       |
| [BUG-026](BUG-026-control-inputs-without-bias.md)       | External control inputs float when they are not driven | interface                                    | Medium   | Open   | Not affected       | Affected           | Affected     | Not affected       |
| [BUG-027](BUG-027-memory-emulator-bus-contention.md)    | Memory emulator drives the data bus against the CPU    | Periphery firmware                           | Critical | Open   | Not affected       | Not affected       | Not affected | Not affected       |
| [BUG-028](BUG-028-transceiver-turnaround.md)            | Interface transceiver reverses before it is disabled   | interface                                    | Low      | Open   | Not affected       | Affected           | Affected     | Not affected       |

A bug is open while at least one component is affected. BUG-027 affects only the test firmware in `periphery/`, which has no column.

| Severity | Meaning                                                        |
| -------- | -------------------------------------------------------------- |
| Critical | The CPU cannot run, or hardware or ROM contents can be damaged |
| High     | Instructions, data or flags are wrong                          |
| Medium   | Limited function is lost and a practical workaround exists     |
| Low      | No functional effect                                           |

The registry tracks emulator faults in the Emulator section below. Faults unique to the netlist simulator are listed in [software-models.md](../software-models.md), because they affect how test results must be read.

## Assembly toolchain

These reports cover `asm_toolchain` and its examples. The affected component is listed separately because the CPU hardware and microcode do not need changes for these faults. See the [ISA audit](../asm-toolchain.md) for the scope of the encoding checks.

| ID                                               | Bug                                                              | Component            | Severity | Status |
| ------------------------------------------------ | ---------------------------------------------------------------- | -------------------- | -------- | ------ |
| [BUG-029](BUG-029-mul-shift-carry.md)            | Multiplication example loses the high bit of the low byte        | Example program      | High     | Fixed  |
| [BUG-030](BUG-030-mul-stack-initialization.md)   | Multiplication example calls a subroutine with SP at zero        | Example program      | High     | Fixed  |
| [BUG-031](BUG-031-immediate-width.md)            | Small constants select the wrong operand width                   | Assembler            | High     | Fixed  |
| [BUG-032](BUG-032-missing-register-encoding.md)  | Unsupported register combinations emit opcode zero               | Assembler            | High     | Fixed  |
| [BUG-033](BUG-033-numeric-literal-overflow.md)   | Numeric literals wrap before range checks                        | Assembler            | High     | Fixed  |
| [BUG-034](BUG-034-directive-strings.md)          | Directive parser rejects quoted strings                          | Assembler            | Medium   | Fixed  |
| [BUG-035](BUG-035-inline-labels.md)              | Parser rejects statements after a label                          | Assembler            | Medium   | Fixed  |
| [BUG-036](BUG-036-assembler-branch-cycles.md)    | Assembler CSV understates untaken branch cycles                  | Assembler metadata   | Low      | Fixed  |
| [BUG-037](BUG-037-flat-rom-data-loss.md)         | Flat ROM output silently drops initialized data                  | Assembler            | High     | Fixed  |
| [BUG-038](BUG-038-bss-counter-wrap.md)           | Successive reservations wrap the assembler BSS counter           | Assembler            | High     | Fixed  |
| [BUG-039](BUG-039-bss-address-limit.md)          | Linker accepts BSS beyond the 16-bit address space               | Linker               | High     | Fixed  |
| [BUG-040](BUG-040-entry-reset-address.md)        | Linker guide omits the reset address constraint                  | Linker documentation | Medium   | Fixed  |
| [BUG-041](BUG-041-symbol-offset.md)              | Defining a new symbol discards its offset                        | Assembler            | Low      | Fixed  |
| [BUG-042](BUG-042-extra-asm-paths.md)            | Extra input paths can overwrite assembly source                  | Assembler CLI        | High     | Fixed  |
| [BUG-043](BUG-043-preprocessor-file-name.md)     | Preprocessing can select a different source file                 | Assembler CLI        | High     | Fixed  |
| [BUG-044](BUG-044-repeated-source-location.md)   | Repeated line markers reorder text bytes                         | Assembler            | High     | Fixed  |
| [BUG-045](BUG-045-cr-comment-termination.md)     | Comments swallow later lines in CR-only source                   | Assembler            | Medium   | Fixed  |
| [BUG-046](BUG-046-section-directive-operands.md) | Section directives silently discard operands                     | Assembler            | Medium   | Fixed  |
| [BUG-047](BUG-047-undefined-local-word.md)       | An undefined local word can bind to another object               | Assembler and linker | High     | Fixed  |
| [BUG-048](BUG-048-weak-symbol-override.md)       | A strong definition cannot override a weak symbol                | Linker               | Medium   | Fixed  |
| [BUG-049](BUG-049-word-relocation-offset.md)     | Large data relocation offsets wrap to zero                       | Assembler            | High     | Fixed  |
| [BUG-050](BUG-050-relocation-input-bounds.md)    | Relocations can overwrite the next input section                 | Linker               | High     | Fixed  |
| [BUG-051](BUG-051-rom-address-limit.md)          | The linker accepts code beyond address 0xFFFF                    | Linker               | High     | Fixed  |
| [BUG-052](BUG-052-rom-bss-overlap.md)            | ROM and BSS can occupy the same address                          | Linker               | High     | Fixed  |
| [BUG-053](BUG-053-flat-bss-limit.md)             | Flat ROM assembly accepts impossible BSS sizes                   | Assembler CLI        | Medium   | Fixed  |
| [BUG-054](BUG-054-overlapping-file-paths.md)     | Output paths can overwrite inputs or each other                  | Toolchain CLI        | High     | Fixed  |
| [BUG-055](BUG-055-partial-object-output.md)      | Failed serialization replaces a valid object with a partial file | Object writer        | Medium   | Fixed  |

## Emulator

These reports compare the C++ emulator with the implemented [ISA](../architecture/isa.md). The [software model notes](../software-models.md) explain which results can be used as evidence about the CPU.

| ID                                               | Bug                                                       | Component | Severity | Status |
| ------------------------------------------------ | --------------------------------------------------------- | --------- | -------- | ------ |
| [BUG-056](BUG-056-emulator-stack.md)             | Stack operations use the wrong addresses and word order   | Emulator  | High     | Open   |
| [BUG-057](BUG-057-emulator-indexed-load.md)      | Indexed loads return an address byte                      | Emulator  | High     | Open   |
| [BUG-058](BUG-058-emulator-carry-jump.md)        | jcx uses the zero flag                                    | Emulator  | High     | Open   |
| [BUG-059](BUG-059-emulator-compare-registers.md) | Compare opcodes select the wrong register                 | Emulator  | High     | Open   |
| [BUG-060](BUG-060-emulator-flag-layout.md)       | FR exposes flags in the wrong bits                        | Emulator  | High     | Open   |
| [BUG-061](BUG-061-emulator-shift-flags.md)       | Shift instructions overwrite flags                        | Emulator  | High     | Open   |
| [BUG-062](BUG-062-emulator-cycles.md)            | Emulator cycle counts differ from the microcode           | Emulator  | Medium   | Open   |
| [BUG-063](BUG-063-emulator-interrupt-entry.md)   | The emulator cannot enter interrupt handlers              | Emulator  | High     | Open   |
| [BUG-064](BUG-064-emulator-reset-state.md)       | Reset starts with a different stack and interrupt state   | Emulator  | Medium   | Open   |
| [BUG-065](BUG-065-emulator-undefined-opcode.md)  | Undefined opcodes let the emulator keep executing         | Emulator  | High     | Open   |
| [BUG-066](BUG-066-emulator-logic-carry.md)       | NAND and XOR discard the modeled ALU carry                | Emulator  | Medium   | Open   |
| [BUG-067](BUG-067-emulator-program-load.md)      | ROM loading can run a partial or missing program          | Emulator  | High     | Open   |
| [BUG-068](BUG-068-emulator-metadata-load.md)     | Invalid instruction metadata is accepted or misread       | Emulator  | Medium   | Open   |
| [BUG-069](BUG-069-emulator-cli-arguments.md)     | Malformed step counts abort or run with a different limit | Emulator  | Medium   | Open   |
| [BUG-070](BUG-070-emulator-memory-dump.md)       | Memory dumps wrap at the end of address space             | Emulator  | Low      | Open   |
