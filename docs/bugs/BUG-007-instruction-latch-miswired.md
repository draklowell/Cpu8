# BUG-007: 74LS373 instruction latch is wired backwards

| Field          | Value                                                             |
| -------------- | ----------------------------------------------------------------- |
| Status         | Open                                                              |
| Severity       | Critical                                                          |
| Modules        | core_1                                                            |
| Parts and nets | U5 (74LS373), U4 pin 2, `~{InstructionReader}`                    |
| Reported       | 2026-12-30, found while comparing the schematics with the gerbers |
| Related        | [BUG-006](BUG-006-instruction-register-clock-hazard.md)           |

## Affected components

| Component  | State        | Affected from          | Affected until |
| ---------- | ------------ | ---------------------- | -------------- |
| Logisim    | Not affected |                        |                |
| Schematics | Affected     | `70c3eae` (2026-01-15) |                |
| PCB        | Not affected |                        |                |

Logisim and the layout contain no U5. A board can still have this fault if the latch was added by hand from the current schematic.

## Description

Commit `70c3eae` replaced the 74LS573 with a 74LS373. The 74LS573 symbol was mirrored and the new symbol was not, so the existing wires now reach the opposite side of the chip.

| U5 pin                  | Function           | Current net            | Correct net            |
| ----------------------- | ------------------ | ---------------------- | ---------------------- |
| 2                       | O0 (output)        | `~{InstructionReader}` | U4.2                   |
| 3                       | D0 (input)         | U4.2                   | `~{InstructionReader}` |
| 5, 6, 9, 12, 15, 16, 19 | O1 to O7 (outputs) | GND                    | Unconnected            |
| 4, 7, 8, 13, 14, 17, 18 | D1 to D7 (inputs)  | Unconnected            | GND                    |

## Impact

A board built from this schematic will not run:

- O0 drives against DECODER1 pin 17.
- U4 pin 2 has no driver, so the instruction register clock is undefined.
- Unconnected LS inputs normally read high. O1 to O7 then drive high into GND, which can damage U5.

## Fix

### Logisim

Not required.

### Schematics

Not fixed. Proposal: mirror the U5 symbol or rewire it as in the "Correct net" column. Pins 1 and 10 stay on GND, pin 11 on `~{Clk}` and pin 20 on VCC. Then run `make netlists`. Do not run it before the fix, because the simulator tests would fail, see Verification.

### PCB

Not required for this bug. Adding U5 to the layout belongs to BUG-006.

### Physical board rework

Not recorded. If a 74LS373 was added by hand, check with the power off that pin 3 connects to DECODER1 pin 17 and pin 2 connects to U4 pin 2.

## Workaround

Use the 74LS573 circuit from `f0b0a7a`.

## Verification

- The symbol placement and pins were read from the schematics at `f0b0a7a`, `70c3eae` and `969ca3d`.
- `simulator/netlists/core_1.frp` still contains the 74LS573, so the simulator does not show this fault.
- The simulator supports the 74LS373 since `73fcc35` (2026-12-30). With netlists exported from the current schematics, it reports conflicts between U5 on core_1 and the GND net of the backplane. Three tests in `test_short_circuit.py` fail for this reason.
