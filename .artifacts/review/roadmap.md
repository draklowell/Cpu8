# Review roadmap

Ordered by dependency and risk. Status on 2026-12-30: the Logisim part of priority 1 is finished, see [simulation-results.md](simulation-results.md). Priority 0 waits for the maintainers. Tool limits are in [logisim.md](../tooling/logisim.md) and [kicad.md](../tooling/kicad.md).

## Priority 0: establish a reference

1. Answer the open questions in [findings.md](findings.md), starting with the reworks on the machine. The manufactured revision is known.
1. Resolve BUG-007, F1 and F2 so that schematics and tracked netlists describe the same design. Decide whether the layouts will follow. Later electrical conclusions depend on this.
1. Approve or correct the preliminary [ISA description](../architecture/isa.md). It lists the decisions that are needed.
1. Choose an option for Logisim internal state access.

Exit criterion: a fresh netlist export loads and passes the simulator tests, and remaining parity differences are explained.

## Priority 1: digital logic and architecture

| Area                           | Status                                                                                            |
| ------------------------------ | ------------------------------------------------------------------------------------------------- |
| ALU and flags                  | Done in Logisim and on the netlists. BUG-001, F20.                                                |
| Branches                       | Done. BUG-009.                                                                                    |
| Control unit and decoding      | Done for the generated images. No microinstruction loads without a driver.                        |
| Registers, `PC`, `SP`, address | Load, hold and count done through all opcodes. Byte carry of the board counters was not targeted. |
| Buses                          | One driver per microinstruction in Logisim. Overlap between steps on the boards is open.          |
| Clock, reset, wait, halt       | Done in Logisim. BUG-006 and F13 need the timing review.                                          |
| Interrupts                     | Done in Logisim. BUG-012, BUG-013, BUG-014, F22. Entry was run only on patched netlists.          |
| ISA compliance                 | Done for all 222 opcodes in Logisim. One state per opcode on the netlists.                        |

### Logisim reference CPU

BUG-008 (`cmp`) is fixed in `db00d5d` and verified in Logisim. Proposed order for the remaining corrections. Each step needs a maintainer decision on the expected behaviour first.

1. BUG-009: conditional jumps and calls. Every loop needs them.
1. BUG-010: byte `pop`. Subroutines that save registers need it.
1. BUG-011: `sbb` and `dcb`. 16-bit arithmetic needs them.
1. BUG-012: interrupt vector. Decide F22 together with it.
1. BUG-015: contention in `FlagRegister`. This is a circuit change. The others are microcode changes.
1. BUG-016: disappears with the first ROM update, if the images are converted as in [datapath-control.md](../architecture/datapath-control.md#control-store).

Decide F13 before the reference is declared complete. BUG-001, BUG-013 and BUG-014 do not exist in Logisim, and BUG-006 has no effect on results there.

## Priority 2: electrical schematics

Start with the items that decide whether programs can run: BUG-001, BUG-006 and the reworks for BUG-002 to BUG-005. Interrupts also need BUG-013 and BUG-014.

| Area                     | Method                                                                                           |
| ------------------------ | ------------------------------------------------------------------------------------------------ |
| Pin assignments          | Compare every IC pin with its datasheet, first for custom symbols and EEPROM control pins.       |
| Logisim equivalence      | Map Logisim signals to board nets and compare behaviour per module, not structure.               |
| Power                    | Check supply pins, decoupling per IC, connector current and total consumption.                   |
| Floating inputs          | List unconnected CMOS inputs from netlists, including unused gates.                              |
| Contention and tri-state | Join boards through the backplane and compute drivers per net. Triage the `pin_to_pin` warnings. |
| Logic families           | Check 74HC inputs driven by 74LS outputs and fan-out. The parts lists mix both families.         |
| Timing                   | Sum worst-case delays from EEPROM address to register setup using datasheet values.              |
| Clock and reset          | Check load, edge rate, stubs and gated clock pulses on the backplane.                            |
| Signal integrity         | Manual layout review of return paths and bus spacing. No simulation tool is configured.          |

## Priority 3: software toolchain

1. Replace manual table copies with one source, or add a check that compares them.
1. Assembler: encoding of every table entry, relocation range, error paths, section limits.
1. Linker: symbol resolution, overlap, ROM size and fill byte.
1. Emulator: flags for each ALU operation, `FR` layout, interrupts, cycle counts. It has no automated tests in the repository.
1. Object dumper: round trip against assembler output.
1. CLI, debugger and CI: resolve F8 in [findings.md](findings.md) and run the complete test suite in CI.

## Priority 4: cross-validation

Not implemented. Proposed design:

- **Test case**: ROM image, initial RAM, interrupt schedule, cycle limit.
- **Trace record**: instruction boundary, `PC`, opcode, `AC`, `XH`, `YH`, `YL`, `ZH`, `ZL`, `SP`, normalized `S`, `Z` and `C`, memory writes, clock count.
- **Comparison point**: the clock edge that loads the instruction register. Compare clocks separately because of F6. Normalize flags because of F5. See [software-models.md](software-models.md).

| Model             | Current access                                                        | Missing                                    |
| ----------------- | --------------------------------------------------------------------- | ------------------------------------------ |
| Logisim           | Register reads and program execution shown with a scratch Java bridge | A maintained adapter with memory writes    |
| Netlist simulator | Registers, buses and VCD from Python                                  | Trace export at instruction boundaries     |
| Emulator          | `TRACE` text output                                                   | Structured trace and initial RAM input     |
| Physical CPU      | Bus captures and scripts in `periphery/`                              | Capture format review, register visibility |

Order: emulator against netlist simulator, then Logisim, then hardware. Physical registers are visible only through bus activity, so test programs should store results to memory. Start with one directed program per opcode, then random programs with fixed seeds.
