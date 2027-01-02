# BUG-021: One clock edge advances the step counter several times

| Field          | Value                                                                                                   |
| -------------- | ------------------------------------------------------------------------------------------------------- |
| Status         | Open                                                                                                    |
| Severity       | High                                                                                                    |
| Modules        | core_2, interface, backplane                                                                            |
| Parts and nets | interface PAD2 pin 2, `~{CLK}` on BC1 pin B73, core_2 U1 (74LS04) pins 11 and 10, STEP1 (74LS161) pin 2 |
| Reported       | 2026-12-31, found in the captures of 2026-01-19 and 2026-01-21                                          |
| Related        | [BUG-020](BUG-020-pulse-gate-delay-width.md), [BUG-026](BUG-026-control-inputs-without-bias.md)         |

## Affected components

| Component  | State        | Affected from          | Affected until |
| ---------- | ------------ | ---------------------- | -------------- |
| Logisim    | Not affected |                        |                |
| Schematics | Affected     | `ab4bd2e` (2025-11-07) |                |
| PCB        | Affected     | `ab4bd2e` (2025-11-07) |                |

Logisim has ideal clock edges. `ab4bd2e` is the first core_2 revision with this step counter clock. Older boards were not checked.

## Description

The external clock enters at interface PAD2 pin 2 and goes directly to all boards. No Schmitt trigger, buffer or termination is present. The net has about 760 mm of track, crosses eight slots, and drives 16 LS and 3 HC inputs. On core_2 a plain 74LS04 inverter turns it into the step counter clock.

A slow or ringing edge can cross the input threshold more than once. The 74LS161 counts every crossing that is long enough. The captures show the result:

| Captures   | Clock edges | Edges that advanced the step by 2 or more     |
| ---------- | ----------- | --------------------------------------------- |
| 2026-01-16 | 934         | 0                                             |
| 2026-01-19 | 1087        | 171 (122 by 2, 32 by 3, 12 by 4, 5 by 6 to 8) |
| 2026-01-20 | 36          | 0                                             |
| 2026-01-21 | 36          | 3 (all by 3)                                  |

In `test_19_jan/debug_7` the steps repeat 0, 2, 4 while the clock is regular at 1 Hz. An `ldi` that needs six clocks takes three. `PC` still counts once per read. The additional edges therefore reach the step counter and not the program counter.

## Impact

- Skipped steps lose register loads, address loads and memory accesses. Any instruction can fail.
- In `test_19_jan/debug_13`, `st [0x4000]` skipped the step that reads the low address byte and wrote to `0x4040`.
- The failure is intermittent. It was absent on 2026-01-16 and frequent on 2026-01-19. A slow clock does not prevent it, because it depends on the edge and not on the period.

## Fix

### Logisim

Not required.

### Schematics

Not fixed. Proposal, not implemented:

1. Replace core_2 U1 (74LS04) with a 74LS14. It has the same pinout and typically 0.8 V of hysteresis.
1. Buffer the clock on interface with two 74LS14 gates between PAD2 pin 2 and BC1 pin B73, and add a series resistor of about 33 to 100 ohm at the output.

### PCB

Not fixed. The interface layout has no buffer. The first step needs no layout change.

### Physical board rework

Not recorded. Untested proposal: put a 74LS14 into the U1 socket of core_2. If the PULSE circuit of BUG-020 is still in use, its pulse becomes longer, about 45 ns typical. Also place a 74LS14 buffer next to PAD2.

## Workaround

None verified. A clock source with fast, clean edges, a short clock wire and a ground wire next to it should reduce the failures.

## Verification

- The step was taken from bits 3 to 6 of the `state` column, using the last samples before and after each falling `~CLK` edge. All debug captures were evaluated. Phases in which reset or halt held the counter are included in the edge counts.
- A probe fault does not explain the result. The clocks per instruction, the address and the bus values agree with the skipped steps.
- The track length and loads were read from the layouts at `61b65db`.
- The cause of the additional edges is an inference. The captures sample every 2 ms and cannot show them. The clock source, its edge rate and the changes to the machine between the test days are not documented. Measure STEP1 pin 2 with an oscilloscope to confirm it.
