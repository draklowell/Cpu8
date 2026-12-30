# BUG-005: PULSE has the wrong polarity and clock edge

| Field          | Value                                                                |
| -------------- | -------------------------------------------------------------------- |
| Status         | Open                                                                 |
| Severity       | High                                                                 |
| Modules        | core_2, with effects on interface, program_counter and stack_pointer |
| Parts and nets | U1 (74LS04), U3 (74LS02), U5 (74LS00), `PULSE` on BC1 pin B74        |
| Reported       | 2026-01-10, `10821d8`                                                |
| Related        | None                                                                 |

## Affected components

| Component  | State        | Affected from          | Affected until         |
| ---------- | ------------ | ---------------------- | ---------------------- |
| Logisim    | Not affected |                        |                        |
| Schematics | Fixed        | `ab4bd2e` (2025-11-07) | `67c8b89` (2026-01-11) |
| PCB        | Affected     | `ab4bd2e` (2025-11-07) |                        |

Logisim uses clocked counters and has no `PULSE` signal. The pulse circuit of the older `main_hub` board was not evaluated.

## Description

The circuit makes a short pulse from `~CLK` and a copy of the clock delayed by three U1 inverters. The board combines them with a NAND gate (U5 pins 12 and 13, output pin 11). `PULSE` therefore idles high and goes low briefly after the falling edge of CLK.

The address, program and stack counters need the opposite. Their load inputs come from NAND gates that combine an enable signal with `PULSE`: interface U1 pins 2 and 5, program_counter U1 pins 5 and 10, and stack_pointer U1 pins 5 and 10. These gates need a pulse that idles low and goes high after the rising edge of CLK.

## Impact

- The active-low load input of a 74193 counter stays active for almost the whole cycle while its enable is high. The counter follows the data bus, including transitions, instead of loading in a short window.
- Loads of the address register, program counter and stack pointer can store wrong values. Memory accesses, jumps, calls, returns and stack operations can fail.
- The result depends on bus timing, so failures can be intermittent.

## Fix

### Logisim

Not required.

### Schematics

Fixed in two steps. No parts were added.

1. `10821d8` (2026-01-10) used a spare U3 gate to invert the pulse. This corrected the polarity but kept the falling edge.
1. `67c8b89` (2026-01-11) replaced the NAND with that U3 NOR gate. This corrected the edge and completed the fix. The gate was temporarily named U4 and became U5 again in `70c3eae`.

| Pin   | Old net on the board | New net              |
| ----- | -------------------- | -------------------- |
| U3.11 | Pull-up R2           | U1.8 (delayed clock) |
| U3.12 | Pull-up R2           | `~CLK`               |
| U3.13 | Unconnected          | `PULSE`              |
| U5.11 | `PULSE`              | Unconnected          |
| U5.12 | U1.8 (delayed clock) | Pull-up R2           |
| U5.13 | `~CLK`               | Pull-up R2           |

### PCB

Not fixed. The layout needs the same six changes.

### Physical board rework

Not recorded. The captures suggest that the circuit changed during testing. On 2026-01-19 all 44 address loads near a clock edge follow the rising `~CLK` edge, which matches neither the manufactured nor the current circuit. On 2026-01-20 the address changes at the start of the step, which fits the manufactured circuit or a `PULSE` input held high. See [hardware-revisions.md](../../.artifacts/hardware-revisions.md#evidence-of-rework-in-the-captures). Untested proposal: bend the six listed pins out of the sockets and wire them to the new nets. U5 pin 11 stays open.

## Workaround

None.

## Verification

Connections were compared in the gerbers at `61b65db` and the schematics at `61b65db`, `10821d8`, `67c8b89` and `969ca3d`. Polarity and edge were derived from the gate functions. Pulse width was not measured.
