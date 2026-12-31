# BUG-026: External control inputs float when they are not driven

| Field          | Value                                                                                                |
| -------------- | ---------------------------------------------------------------------------------------------------- |
| Status         | Open                                                                                                 |
| Severity       | Medium                                                                                               |
| Modules        | interface, with effects on all boards                                                                |
| Parts and nets | PAD2 pins 2 (`~{Clk}`), 15 (`~{Wait}`), 16 (`IntReq`) and 18 (`Reset`)                               |
| Reported       | 2026-12-31, found while listing nets without a driver                                                |
| Related        | [BUG-021](BUG-021-clock-input-conditioning.md), [BUG-025](BUG-025-unsynchronized-external-inputs.md) |

## Affected components

| Component  | State        | Affected from          | Affected until |
| ---------- | ------------ | ---------------------- | -------------- |
| Logisim    | Not affected |                        |                |
| Schematics | Affected     | `61b65db` (2025-11-20) |                |
| PCB        | Affected     | `61b65db` (2025-11-20) |                |

Logisim drives these inputs from pins with a defined value. `61b65db` is the earliest revision checked, so the origin is not traced.

## Description

Four control inputs go from PAD2 directly to logic inputs. None has a pull-up or pull-down resistor, and no board creates a reset at power-on. An open LS input normally reads high, with little noise margin. An open HC input has no defined level.

| Signal    | PAD2 pin | Inputs      | Effect when open                                   |
| --------- | -------- | ----------- | -------------------------------------------------- |
| `IntReq`  | 16       | 1 LS        | Reads as a permanent interrupt request             |
| `~{Wait}` | 15       | 1 LS        | Normally no wait. Noise can stop the step counter. |
| `Reset`   | 18       | 8 LS, 8 HC  | Undefined. Each board can see a different level.   |
| `~{Clk}`  | 2        | 16 LS, 3 HC | Noise can act as a clock                           |

`periphery/periphery.ino` does not drive any of these pins.

## Impact

- After power-on the step counter, `PC`, `SP`, address and instruction registers have random contents until an external reset. The CPU can execute random microinstructions, including memory writes.
- An open `IntReq` requests interrupts permanently. BUG-013 hides this for all but the first clock after reset.
- A loose wire at PAD2 causes failures that look like logic faults.

## Fix

### Logisim

Not required.

### Schematics

Not fixed. Proposal, not implemented, on interface:

| Signal    | Addition                                                                                   |
| --------- | ------------------------------------------------------------------------------------------ |
| `IntReq`  | 1 kohm to GND                                                                              |
| `~{Wait}` | 4.7 kohm to VCC                                                                            |
| `Reset`   | Schmitt trigger buffer with an RC network at its input that keeps reset active at power-on |
| `~{Clk}`  | 4.7 kohm to VCC at the input of the buffer from BUG-021                                    |

A resistor alone does not work for `Reset`. The LS inputs source 3.2 mA, so a pull-down would have to be 250 ohm or less.

### PCB

Not fixed. The layout needs the added parts.

### Physical board rework

Not recorded. Untested proposal: solder the resistors for `IntReq` and `~{Wait}` between the PAD2 pins and GND or VCC. Build the reset circuit on the external adapter.

## Workaround

Drive all four inputs externally at all times. Keep `Reset` high during power-on and for a short time after the supply is stable.

## Verification

- The nets were joined across all eight boards with the layouts at `61b65db`. These four are the only signal nets without a driver on a board. No resistor on any board connects to them.
- The input currents come from the LS datasheets.
- How these pins were wired during the tests in January 2026 is not documented.
