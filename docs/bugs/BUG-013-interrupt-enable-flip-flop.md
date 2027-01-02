# BUG-013: Interrupt enable lasts one clock

| Field          | Value                                                                                                                                                     |
| -------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Status         | Open                                                                                                                                                      |
| Severity       | High                                                                                                                                                      |
| Modules        | core_1                                                                                                                                                    |
| Parts and nets | U3 (74LS109) pins 2 (J), 3 (`~K`) and 7 (`~Q`), `~{IntDisable}`, `IntEnable`                                                                              |
| Reported       | 2026-12-30, found while comparing the netlists with Logisim                                                                                               |
| Related        | [BUG-012](BUG-012-interrupt-vector-address.md), [BUG-014](BUG-014-interrupt-constant-not-driven.md), [BUG-025](BUG-025-unsynchronized-external-inputs.md) |

## Affected components

| Component  | State        | Affected from          | Affected until |
| ---------- | ------------ | ---------------------- | -------------- |
| Logisim    | Not affected |                        |                |
| Schematics | Affected     | `5944153` (2025-11-07) |                |
| PCB        | Affected     | `5944153` (2025-11-07) |                |

Logisim inverts both control bits before its J and K inputs and holds the state correctly. This was checked at `969ca3d`. The older `main_hub` schematic (`406939b`) used the same chip with J on `IntEnable`, `~K` on `~{IntDisable}` and output Q. The error appeared when the circuit moved to core_1.

## Description

U3 stores "interrupts disabled" on Q. Its `~Q` output (pin 7) enables requests at U1 pin 2 (74LS00). Reset clears Q, so interrupts start enabled.

Both control nets idle high and go low for one clock. This includes `IntEnable`, although its name has no bar. The generator drives both bits active low since `e0c78b1`.

| Microinstruction | J (`~{IntDisable}`) | `~K` (`IntEnable`) | 74LS109 action | Required action |
| ---------------- | ------------------- | ------------------ | -------------- | --------------- |
| Any other        | 1                   | 1                  | Set            | Hold            |
| `inte`           | 1                   | 0                  | Toggle         | Clear           |
| `intd`           | 0                   | 1                  | Hold           | Set             |

`~K` has the correct polarity. J is missing an inverter. The flip-flop is set on every ordinary clock, which disables interrupts.

## Impact

- After reset, interrupts are enabled only until the first clock edge.
- After `inte`, they are enabled for one clock. A request is accepted only if it is active in the first fetch step of `inte` itself. Later requests are ignored.
- `intd` has no additional effect. The failure is constant.

## Fix

### Logisim

Not required.

### Schematics

Not fixed. Proposal: use the spare NOR gate of U4 (74LS02) as an inverter. No parts are added.

| Pin        | Current net     | New net         |
| ---------- | --------------- | --------------- |
| U4.8, U4.9 | Pull-up R2      | `~{IntDisable}` |
| U4.10      | Unconnected     | U3.2            |
| U3.2 (J)   | `~{IntDisable}` | U4.10           |

### PCB

Not fixed. The layout needs the same four changes.

### Physical board rework

Not recorded. Untested proposal: bend U3 pin 2 and U4 pins 8, 9 and 10 out of their sockets. Connect U4 pins 8 and 9 to the socket contact of U3 pin 2, and U4 pin 10 to U3 pin 2.

## Workaround

None for normal interrupts. A program can poll by executing `inte` repeatedly.

## Verification

- The nets of U3 were read from the layouts since `5944153`, the gerbers at `61b65db` and the schematic at `969ca3d`. They are identical.
- The netlist simulator shows `~Q` high until the first clock after reset and for one clock after `inte`.
- With the proposed wiring in a scratch copy of the netlist, `~Q` stays high after reset, goes low after `intd`, stays low, and goes high after `inte`.
- Accepting a request was derived from the logic. The simulator holds the request input low. Nothing was measured on a real board.
