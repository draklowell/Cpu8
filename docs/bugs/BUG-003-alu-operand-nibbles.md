# BUG-003: ALU operand nibbles are crossed

| Field          | Value                                                     |
| -------------- | --------------------------------------------------------- |
| Status         | Open                                                      |
| Severity       | High                                                      |
| Modules        | alu_hub                                                   |
| Parts and nets | U4 and U5 (74LS181), `HIGH0` to `HIGH7`, `LOW0` to `LOW7` |
| Reported       | 2026-01-07, `4e932b4`                                     |
| Related        | None                                                      |

## Affected components

| Component  | State        | Affected from          | Affected until         |
| ---------- | ------------ | ---------------------- | ---------------------- |
| Logisim    | Not affected |                        |                        |
| Schematics | Fixed        | `0908338` (2025-11-02) | `4e932b4` (2026-01-07) |
| PCB        | Affected     | `0908338` (2025-11-02) |                        |

The Logisim ALU connects both low nibbles to one 74181 and both high nibbles to the other. This was checked at `969ca3d`.

## Description

U4 is the low ALU slice and U5 is the high slice. Each must receive the matching nibbles of both argument registers. The A operand is `HIGH0` to `HIGH7` and the B operand is `LOW0` to `LOW7`.

| Slice | A input on the board | B input on the board | Correct A | Correct B |
| ----- | -------------------- | -------------------- | --------- | --------- |
| U4    | `HIGH0-3`            | `LOW4-7`             | `HIGH0-3` | `LOW0-3`  |
| U5    | `LOW0-3`             | `HIGH4-7`            | `HIGH4-7` | `LOW4-7`  |

## Impact

- Two-operand instructions combine the wrong nibbles. This includes `add`, `adc`, `sub`, `sbb`, `cmp`, `nand`, `nor` and `xor`.
- `inc`, `dec`, `icc`, `dcb` and `not` use only the A operand. Their upper nibble comes from `LOW0-3`, so it is wrong unless that nibble happens to match.
- Results and flags are wrong. The failure depends on the operands.

## Fix

### Logisim

Not required.

### Schematics

Fixed in `4e932b4` by rewiring 12 pins. No parts were added.

| Pin   | Function | Old net | New net |
| ----- | -------- | ------- | ------- |
| U4.1  | B0       | `LOW4`  | `LOW0`  |
| U4.22 | B1       | `LOW5`  | `LOW1`  |
| U4.20 | B2       | `LOW6`  | `LOW2`  |
| U4.18 | B3       | `LOW7`  | `LOW3`  |
| U5.2  | A0       | `LOW0`  | `HIGH4` |
| U5.23 | A1       | `LOW1`  | `HIGH5` |
| U5.21 | A2       | `LOW2`  | `HIGH6` |
| U5.19 | A3       | `LOW3`  | `HIGH7` |
| U5.1  | B0       | `HIGH4` | `LOW4`  |
| U5.22 | B1       | `HIGH5` | `LOW5`  |
| U5.20 | B2       | `HIGH6` | `LOW6`  |
| U5.18 | B3       | `HIGH7` | `LOW7`  |

### PCB

Not fixed. The layout needs the same 12 changes.

### Physical board rework

Not recorded. Untested proposal: bend the 12 listed pins out of the sockets and wire each to its new net.

## Workaround

None.

## Verification

Connections were compared in the gerbers and layout at `61b65db` and the schematics at `61b65db` and `969ca3d`. The fault was not measured on a real board in isolation. In captures of 2026-01-19, `inc-ac` returned 0x74 for 0x64 and 0x70 for 0x60. The ALU path failed in those runs, but this bug alone does not explain a wrong low nibble. See [hardware-revisions.md](../../.artifacts/hardware-revisions.md#evidence-of-rework-in-the-captures).
