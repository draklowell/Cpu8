# Review findings

Findings of the review on 2026-12-30, numbered F1 to F22. Confirmed CPU defects are described only in the [bug registry](../../docs/bugs/README.md). This page maps the older numbers to canonical bugs and keeps the findings that do not belong in the registry. Do not assign new F numbers. Follow `AGENTS.md` for new findings.

Methods and test programs are in [simulation-results.md](simulation-results.md), the manufacturing analysis is in [hardware-revisions.md](../hardware-revisions.md).

## Mapping to the bug registry

| Finding | Subject                                                   | Classification                                                      | Canonical location                                                       |
| ------- | --------------------------------------------------------- | ------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| F1      | Tracked `core_1` and `core_2` netlists are stale          | Tooling                                                             | [Below](#f1-stale-netlists)                                              |
| F2      | Fresh netlists do not load in the simulator               | Tooling, consequence of BUG-007                                     | [Below](#f2-fresh-netlists-do-not-load)                                  |
| F3      | Boards differ from their schematics                       | Documented, five root causes                                        | BUG-002, BUG-003, BUG-004, BUG-005, BUG-006                              |
| F4      | ERC results                                               | `core_1` `U5` documented. The rest is not a defect or not triaged.  | BUG-007, [below](#f4-remaining-erc-results)                              |
| F5      | `FR` layout in the emulator                               | Emulator fault                                                      | [software-models.md](software-models.md)                                 |
| F6      | ALU cycle counts in the emulator                          | Emulator fault                                                      | [software-models.md](software-models.md)                                 |
| F7      | Two inverted control bits                                 | Resolved, intentional                                               | [datapath-control.md](../architecture/datapath-control.md#control-store) |
| F8      | CI toolchain                                              | Infrastructure                                                      | [Below](#f8-ci-does-not-follow-the-project-toolchain)                    |
| F9      | Zero flag logic                                           | Documented                                                          | BUG-001                                                                  |
| F10     | Interrupt vector address                                  | New confirmed bug                                                   | BUG-012                                                                  |
| F11     | Interrupt enable flip-flop                                | New confirmed bug                                                   | BUG-013                                                                  |
| F12     | Gated register clocks                                     | Documented for one of ten registers, important evidence was missing | BUG-006                                                                  |
| F13     | `NotWait` holds only the step counter                     | Needs a decision                                                    | [Below](#f13-wait-cycles-repeat-the-current-microinstruction)            |
| F14     | `FlagRegister` contention in Logisim                      | New confirmed bug                                                   | BUG-015                                                                  |
| F15     | Operands of not-taken jumps and calls                     | Documented                                                          | BUG-009                                                                  |
| F16     | Byte `pop`                                                | New confirmed bug                                                   | BUG-010                                                                  |
| F17     | `cmp`                                                     | Documented                                                          | BUG-008                                                                  |
| F18     | `sbb` and `dcb`                                           | New confirmed bug                                                   | BUG-011                                                                  |
| F19     | Emulator semantics                                        | Emulator fault                                                      | [software-models.md](software-models.md)                                 |
| F20     | 74181 carry in the simulator                              | Simulator fault                                                     | [software-models.md](software-models.md)                                 |
| F21     | Undefined opcodes in Logisim                              | New confirmed bug, fixed in the generator                           | BUG-016                                                                  |
| F22     | `inth` leaves interrupts enabled                          | Needs a decision                                                    | [Below](#f22-interrupt-entry-leaves-interrupts-enabled)                  |
| none    | The interrupt constant `0x1C` has no driver on the boards | New confirmed bug, found by the audit of F1 to F22                  | BUG-014                                                                  |

"Confirmed" means that the behaviour was reproduced or read from the design files and contradicts other project sources. The maintainers have not confirmed the intent. No defect was measured on a real board.

### Why F12 is part of BUG-006

BUG-006 first described glitches on the instruction register clock. F12 found that all 74574 registers have the same gate, and that no glitch is needed: the load strobe of the next step arrives while CLK is still high. The registry treats one root cause as one bug and does not close a range for a partial fix. BUG-006 therefore covers all ten registers, and `f0b0a7a` is recorded as a partial fix.

## Findings outside the registry

### F1. Stale netlists

Compared a fresh CADSTAR export with `simulator/netlists`. The other six boards match except for the header.

- `core_1`: the schematic has `U5` as 74LS373. The tracked netlist has 74LS573 with a different pinout. Schematic commit `70c3eae` (2026-01-15) is newer than the last netlist update `f0b0a7a` (2026-01-11).
- `core_2`: two terminals on one net are `U5.12` and `U5.13` in the export and `U4.12` and `U4.13` in the tracked file, which also declares an extra `U4` 74LS00.

Impact: simulator tests, CI and `dragonfly inspect` describe an older design.

### F2. Fresh netlists do not load

With fresh netlists in a scratch copy, 7 tests in `test_short_circuit.py` fail and 247 simulator tests pass. The loader raises `Unknown component type 74LS373`. An `ic74373.py` model exists, but [parser.py](../../simulator/simulator/engine/parser.py) does not map the 74LS373 or 74HC373 names. Running `make netlists` in the working tree will cause this.

Branch `feat/sim-74ls373` (`73fcc35`, not merged at `776c4e7`) adds the 74LS373 to the simulator. A fresh `core_1` netlist would then load and show BUG-007, so `make netlists` stays unsafe until BUG-007 is fixed.

### F4. Remaining ERC results

- `backplane`: two `power_pin_not_driven` errors on `#PWR01` and `#PWR02`. Probably a missing power flag.
- `pin_to_pin` warnings: 16 each on `pc` and `step_counter`, 8 on `alu_hub`, 8 on `core_1` (all on `U5`, see above), 5 on `core_2`, 2 on `register_file_accum`. The others are not triaged.
- `core_2`: `STATE8`, `STATE9` and `STATE10` share nets with `SignOut`, `~{CarryOut}` and `ZeroOut`.

### F8. CI does not follow the project toolchain

[short-circuit-check.yml](../../.github/workflows/short-circuit-check.yml) installs KiCad 8 and Python 3.12. The schematics use the KiCad 9 format and `pyproject.toml` requires Python 3.14. Export runs with `continue-on-error`, and tracked netlists satisfy the later existence check, so a failed export would still give a passing test. The CI logs were not inspected.

### F13. Wait cycles repeat the current microinstruction

`NotWait` stops only the step counter. In Logisim every other action continues, so `PC`, `SP` and the address advance once per wait cycle. Verified with random wait cycles on all opcodes. On the boards `/~{Wait}` also reaches only `core_2` `U5`. A device cannot stretch a memory read that increments `PC`. No documentation states what the signal is for.

Not registered as a bug because the purpose of the signal is unknown. The pin has existed since `84c7ac7`. If it is meant to stretch slow memory accesses, this is a defect on Logisim and `core_2`: every fetch increments `PC` in its memory step, so a wait cycle there skips bytes. If it is only a pause, it must be limited to steps without side effects. The audit reproduced the effect on the tracked netlists: one wait cycle in the operand read of `ldi ac, 0x12` loaded the next byte and advanced `PC` once too often.

### F22. Interrupt entry leaves interrupts enabled

`inth` neither disables interrupts nor saves `FR`. A request that is still active after the first handler instruction starts `inth` again, unless that instruction is `intd`. Verified in Logisim. This can be intended, but no document describes a handler protocol.

Not registered as a bug because a handler can start with `intd` and save `FR` itself. A second entry can still occur before `intd` takes effect if the request stays active.

### Unverified lead: interrupt request is not synchronised

`core_1` `U1` passes the request directly to `STATE15`, which switches the EEPROM banks. In one simulation of the audit, a request that changed while CLK was low decremented `SP` once too often. A change while CLK was high did not. The simulator reads floating nets as low, so this can be a model artefact. It needs its own investigation before it can be registered.

## Open questions

1. Which reworks are fitted on the machine? See [hardware-revisions.md](../hardware-revisions.md#open-questions-for-the-maintainers). Is BUG-001 corrected there?
1. BUG-008 to BUG-012: do the maintainers accept the expected behaviour in the reports as the specification?
1. Which microcode image is in the EEPROMs, and from which commit?
1. What clock frequency and duty cycle does the machine use? This decides whether the early load of BUG-006 occurs.
1. What is `NotWait` for (F13)?
1. Should `inth` disable interrupts and save `FR` (F22)?
1. Should the carry flag be defined after logic instructions, and should shifts change flags?
1. Is the emulator meant to be accurate in cycles and stack layout, or only a quick functional tool? Should its faults have a registry?
1. Is `dragonfly.circ` abandoned or planned work?
