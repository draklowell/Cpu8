# CPU verification suite

`verification/` tests the CPU designs, not the project software. Its tests fail while a design has a bug. They are not part of `make test`.

## Targets

| Target      | Design under test                       | Simulation                                               | Command                 |
| ----------- | --------------------------------------- | -------------------------------------------------------- | ----------------------- |
| `logisim`   | `logisim/main.circ`                     | Logisim-evolution 3.9.0 without a window                 | `make verify-logisim`   |
| `schematic` | Netlists exported from `*.kicad_sch`    | Event-driven, one tick of delay per chip, 10 for EEPROMs | `make verify-schematic` |
| `pcb`       | Pad connections read from `*.kicad_pcb` | Same as `schematic`                                      | `make verify-pcb`       |

`make verify` runs all three. The Logisim target needs Java 21. The KiCad targets need Docker for the pinned KiCad 9.0.7 image. Older KiCad versions cannot read the schematics.

Pass pytest options with `VERIFY_OPTIONS`:

```bash
make verify-pcb VERIFY_OPTIONS="-k interface"
```

## Test levels

| Directory       | Subject                                                        |
| --------------- | -------------------------------------------------------------- |
| `instructions/` | Programs on the complete CPU, compared with a reference model  |
| `kicad/`        | Single boards, wiring, gerbers and the KiCad rule checks       |
| `logisim/`      | Single Logisim circuits and the microcode embedded in the ROMs |

Board tests use the designs exactly as drawn. Several wiring bugs stop the complete CPU, which would hide every other fault. Instruction tests therefore apply the reworks from the bug reports to the netlists first. `verification/repairs.py` lists them. A rework is skipped when its fault is no longer in the design. One smoke test runs the complete CPU without any rework.

## Fuzzing

`logisim/test_fuzz.py` runs random programs on the Logisim model and compares every read, write and interrupt acknowledge with the reference model. The generator in `verification/fuzzing.py` uses all defined instructions except `inth`, prefers boundary values such as 0x00, 0x7F and 0xFF, and jumps through the whole address space. Each program ends with a dump of all registers and then `hlt` or an undefined opcode. Every seed runs once without interrupts and once with interrupt requests at random clocks.

A failure names the seed and the instruction after which the first wrong result appears. Use the options to run more programs or to repeat one seed:

```bash
make verify-logisim VERIFY_OPTIONS="-k fuzz --fuzz-seed 1000 --fuzz-programs 200"
make verify-logisim VERIFY_OPTIONS="-k fuzz --fuzz-seed 1042 --fuzz-programs 1"
```

The seeds run in one worker, so start several commands with different seeds to use more cores. The fuzzer does not generate loops, self-modifying code, wait requests or a reset during a program. It does not detect [BUG-016](bugs/BUG-016-logisim-undefined-opcodes.md) in Logisim 3.9.0, where the outputs of the halted CPU stay correct. The control store tests cover this bug.

## Known bugs

A test that fails because of a recorded bug carries its identifier:

```python
@pytest.mark.bug("BUG-001")
```

The marker only labels the report. The test still fails. A label counts only for the designs that the table in the [bug registry](bugs/README.md) lists as affected, so a fixed bug that returns is reported as unknown. Use `targets=("schematic", "pcb")` when a bug exists in a design without affecting the tested behavior. The summary lists the failures per bug and, separately, every failure without a known bug. A failure of the second kind is a new bug or a regression. Record it in the registry.

When a design is fixed, its tests pass without changes to the suite. Keep the marker, because the tests guard against a regression.

## Limits

- Delays are uniform. The simulation finds wrong logic, wiring, contention and clock hazards of a full gate delay. It does not check setup times or signal integrity.
- Undriven inputs read as low by default. An unconnected 74193 count input reads as high, see [BUG-017](bugs/BUG-017-program-counter-open-down-input.md).
- The `pcb` target describes the layout files. Reworks made by hand on the real boards are not visible to it.
- Carry after a logic operation is unspecified and not checked.
- The memory model stores one byte per clock, after the bus has settled. Address changes while `NotMemWrite` is low are not reported. On the boards the address can change for a gate delay at the start of a write. An asynchronous RAM needs a write strobe that excludes this time.
- The Logisim circuit `Main`, which connects the CPU to its peripherals, is not tested.
- The bug table counts only failed assertions. Other exceptions are listed as test bench errors and say nothing about the design.
- Two of the 38 ground contacts of core_3, A41 and B41, are open. The connectivity test accepts this.

## Continuous integration

`.github/workflows/verification.yml` runs one job per target. Each job adds its table to the run summary and stores a JUnit report. A job stays red until its design has no open bug.
