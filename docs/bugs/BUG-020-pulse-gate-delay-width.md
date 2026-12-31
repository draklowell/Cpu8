# BUG-020: PULSE width depends on gate delays

| Field          | Value                                                                                                                                       |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| Status         | Open                                                                                                                                        |
| Severity       | High                                                                                                                                        |
| Modules        | core_2, with effects on interface, program_counter and stack_pointer                                                                        |
| Parts and nets | core_2 U1 (74LS04) pins 8 to 13, U3 (74LS02) pin 13, U5 (74LS00) pin 11, `PULSE` on BC1 pin B74, load inputs of twelve 74193                |
| Reported       | 2026-12-31, by the maintainer. Confirmed against the datasheets.                                                                            |
| Related        | [BUG-005](BUG-005-pulse-polarity-and-edge.md), [BUG-021](BUG-021-clock-input-conditioning.md), [BUG-022](BUG-022-hc-inputs-on-ls-levels.md) |

## Affected components

| Component  | State        | Affected from          | Affected until |
| ---------- | ------------ | ---------------------- | -------------- |
| Logisim    | Not affected |                        |                |
| Schematics | Affected     | `ab4bd2e` (2025-11-07) |                |
| PCB        | Affected     | `ab4bd2e` (2025-11-07) |                |

Logisim uses counters with a synchronous load and has no `PULSE`. BUG-005 covers the polarity and edge of the pulse. Its fix does not change the pulse width. The older `main_hub` board was not evaluated.

## Description

core_2 detects a clock edge by comparing `~CLK` with a copy that passed through three inverters of U1. The current schematic combines them in U3 (pin 13), the manufactured board in U5 (pin 11). The pulse lasts only as long as the three inverters delay the signal. This pulse opens the asynchronous load inputs of the counters.

| Quantity                                                                       | Value                                               |
| ------------------------------------------------------------------------------ | --------------------------------------------------- |
| Delay of three 74LS04 gates                                                    | 28 ns typical, 45 ns maximum, no guaranteed minimum |
| Load pulse required by the 74LS193 on interface                                | 20 ns                                               |
| Load pulse required by the 74HC193 on program_counter and stack_pointer, 4.5 V | 24 ns at 25 °C, 30 ns over temperature              |

The typical pulse is already shorter than the 74HC193 limit over temperature. A fast 74LS04 makes it shorter. The datasheet delays apply to a 15 pF load. `PULSE` drives six inputs on three boards through about 280 mm of track, which slows its edges and changes the width at each receiver.

Datasheets: [SN74LS04](https://www.ti.com/lit/ds/symlink/sn74ls04.pdf), [SN74LS193, page 8](https://www.ti.com/lit/ds/symlink/sn74ls193.pdf), [SN74HC193, page 6](https://www.ti.com/lit/ds/symlink/sn74hc193.pdf).

## Impact

- With the circuit of the current schematic, the address register, `PC` and `SP` can miss a load or load only some bits. Fetches, memory accesses, jumps, calls, returns and stack operations then use a wrong address.
- A slower clock does not help, because the pulse width does not depend on the clock period.
- The failure is intermittent and depends on the installed chips, supply voltage and temperature. A 74HC04 or 74F04 in place of U1 changes the width.
- On the manufactured board BUG-005 hides this fault. There the load input stays open except during the short pulse.

## Fix

### Logisim

Not required.

### Schematics

Not fixed. Proposal, not implemented: remove the edge detector and use `~CLK` as `PULSE`. The counters then load during the whole low phase of CLK and close at the rising edge. The count inputs are gated in the same way.

| Pin     | Current net | New net     |
| ------- | ----------- | ----------- |
| BC1.B74 | `PULSE`     | `~CLK`      |
| U3.13   | `PULSE`     | Unconnected |
| U3.11   | U1.8        | Pull-up R2  |
| U3.12   | `~CLK`      | Pull-up R2  |

The load strobes must be stable before CLK goes low. The high phase of CLK must therefore be longer than the delay of the step counter, the EEPROM (150 to 350 ns) and the decoder. The count inputs already need this.

For a new board revision, counters with a synchronous load such as the 74LS169 need neither a pulse nor a gated clock. If a pulse is required, derive it from flip-flops and a faster clock.

### PCB

Not fixed. The layout needs `BC1.B74` on `~CLK` and U5 pin 11 disconnected.

### Physical board rework

Not recorded. On 2026-01-19 the address changed at the rising `~CLK` edge, which fits this proposal. See [hardware-revisions.md](../hardware-revisions.md#evidence-of-rework-in-the-captures). Untested proposal: bend the pin that drives `PULSE` out of its socket on core_2. This is U5 pin 11 on a board without rework and U3 pin 13 after the BUG-005 rework. Then connect the adjacent contacts B73 and B74 of one backplane slot.

## Workaround

None in software.

## Verification

- The nets were read from the layouts at `61b65db` and from the tracked netlists at `adfa052`.
- The delays and limits come from the linked datasheets. The pulse width was not measured.
- In a scratch copy of the netlist simulator, `PULSE` on `~CLK` gave the same final registers and the same five memory writes as the present circuit. The program used `ldi sp`, `push`, `call`, `ret`, `jmp`, `st` and `ld`.
- The microcode never loads a counter from a value that depends on the same counter, so the longer load window creates no feedback.
- The simulator does not check pulse widths and cannot show this fault.
