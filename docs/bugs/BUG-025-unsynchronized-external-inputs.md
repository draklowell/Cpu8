# BUG-025: IRQ and WAIT are used without synchronization

| Field          | Value                                                                                                                                                    |
| -------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Status         | Open                                                                                                                                                     |
| Severity       | High                                                                                                                                                     |
| Modules        | core_1, core_2, core_3, interface                                                                                                                        |
| Parts and nets | core_1 U1 (74LS00) pins 1 and 3, `/IRQ`, `STATE15`, core_2 U5 (74LS00) pins 3, 8 and 10, `~{Wait}`, STEP1 (74LS161) pins 7 and 10                        |
| Reported       | 2026-12-31, found while tracing external signals to clocked parts                                                                                        |
| Related        | [BUG-013](BUG-013-interrupt-enable-flip-flop.md), [BUG-014](BUG-014-interrupt-constant-not-driven.md), [BUG-026](BUG-026-control-inputs-without-bias.md) |

## Affected components

| Component  | State        | Affected from          | Affected until |
| ---------- | ------------ | ---------------------- | -------------- |
| Logisim    | Not affected |                        |                |
| Schematics | Affected     | `5944153` (2025-11-07) |                |
| PCB        | Affected     | `5944153` (2025-11-07) |                |

In Logisim all parts see an input change at the same instant and setup times do not exist. The commits refer to the interrupt path. `ab4bd2e` (2025-11-07) added the wait path on core_2.

## Description

External devices change `IRQ` and `~{WAIT}` at any time relative to the clock. Neither signal passes through a flip-flop.

**IRQ.** core_1 U1 combines it with the interrupt enable and drives `STATE15` directly. `STATE15` selects one of the two EEPROM banks. In the first fetch step the banks differ:

| Bank      | Load target          | Step counter |
| --------- | -------------------- | ------------ |
| Normal    | Address high         | Advance      |
| Interrupt | Instruction register | Clear        |

If `IRQ` changes shortly before the rising clock edge, the bank switch is still in progress at the edge. The path to the step counter alone takes up to about 120 ns: two gates (30 ns), the EEPROM output enable (70 ns) and the setup time (20 ns). The path to the instruction register is longer because it also passes the decoder. The two parts can therefore make different decisions.

**WAIT.** `~{WAIT}` passes two gates of core_2 U5 and reaches the count enables of STEP1. The 74LS161 needs them stable for 20 ns before the edge. If this is violated, some of its four bits can count and others not.

## Impact

- **Step cleared, instruction register not loaded:** the previous instruction runs again.
- **Instruction register loaded, step not cleared:** `inth` starts in a wrong step and pushes a wrong or incomplete return address.
- **WAIT:** the step counter can go to an unrelated step.
- The failure is rare and depends on the moment of the input change. Its probability grows with the clock frequency and with the number of requests.
- BUG-013 and BUG-014 prevent working interrupts today and hide the first two cases. Fixing them exposes this bug.

## Fix

### Logisim

Not required. If the hardware gets synchronizers, add the same flip-flops, because they delay the inputs.

### Schematics

Not fixed. Proposal, not implemented: pass each signal through two flip-flops in series, for example one 74LS74 per signal. Clock them with the falling edge of CLK, which is the rising edge of `~{CLK}`. The outputs then change half a clock before the next rising edge. The low phase of CLK must be longer than the paths above.

- **IRQ:** connect the synchronized signal to core_1 U1 pin 1 instead of `/IRQ`.
- **WAIT:** connect it to core_2 U5 pin 10 instead of `~{Wait}`. Preset these flip-flops during reset so that the CPU does not wait.

An `IRQ` level must stay active until it is acknowledged.

### PCB

Not fixed. The layouts have no synchronizers. The unused half of core_1 U3 (74LS109) could replace one flip-flop.

### Physical board rework

Not recorded. Untested proposal: synchronize both signals outside the CPU, on the adapter at PAD2 pins 15 and 16, with `~{CLK}` from pin 2. This needs no change on the boards.

## Workaround

Let the external device change `IRQ` and `~{WAIT}` only directly after a falling edge of CLK. Keep `IRQ` low and `~{WAIT}` high if they are not used.

## Verification

- The paths were read from the layouts at `61b65db` and the tracked netlists at `adfa052`.
- All defined opcodes, flags and steps of both banks were compared at `adfa052`. They differ only in the first fetch step and always in the way shown above.
- The delays are maxima from the datasheets of the [SN74LS00](https://www.ti.com/lit/ds/symlink/sn74ls00.pdf), [SN74LS04](https://www.ti.com/lit/ds/symlink/sn74ls04.pdf), [AT28C256-15](https://ww1.microchip.com/downloads/en/DeviceDoc/doc0006.pdf) and [SN74LS161A, page 14](https://www.ti.com/lit/ds/symlink/sn74ls161a.pdf).
- The wrong results were derived from the circuit. They were neither simulated nor observed. The simulator holds `IRQ` low.
