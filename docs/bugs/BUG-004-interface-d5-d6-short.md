# BUG-004: External data bits D5 and D6 share one bus line

| Field          | Value                                    |
| -------------- | ---------------------------------------- |
| Status         | Open                                     |
| Severity       | High                                     |
| Modules        | interface                                |
| Parts and nets | U4 (74LS245) pin 12 (B6), `BUS5`, `BUS6` |
| Reported       | 2026-01-10, `3e2a521`                    |
| Related        | None                                     |

## Affected components

| Component  | State        | Affected from          | Affected until         |
| ---------- | ------------ | ---------------------- | ---------------------- |
| Logisim    | Not affected |                        |                        |
| Schematics | Fixed        | `12d6efa` (2025-10-25) | `3e2a521` (2026-01-10) |
| PCB        | Affected     | `12d6efa` (2025-10-25) |                        |

Logisim has no external bus transceiver. The current layout was created in `8ca95f2` with the same error.

## Description

U4 connects the external data bus on PAD2 to the internal bus. Pins 12 (B6) and 13 (B5) are both on `BUS5`. Pin 12 must be on `BUS6`. As a result `BUS6` has no connection to the transceiver.

## Impact

- **Reads from outside:** U4 drives external D5 and D6 onto `BUS5` together. If they differ, two outputs drive against each other, which can overload U4. `BUS6` is not driven, so bit 6 of every fetched instruction, operand and data byte is undefined.
- **Writes to outside:** external D6 always copies D5.
- Bytes with equal D5 and D6 can still appear correct, so the fault can look intermittent.

## Fix

### Logisim

Not required.

### Schematics

Fixed in `3e2a521`. U4 pin 12 moved from `BUS5` to `BUS6`. No parts were added.

### PCB

Not fixed. U4 pin 12 must move from `BUS5` to `BUS6`.

### Physical board rework

Not recorded. The logs from 2026-01-19 contain writes of 0x33 and 0x40. D5 and D6 differ in both values, which an unmodified board cannot produce. Captures from 2026-01-16 already show 0x21 and 0x33 passing unchanged from memory to the internal bus. A rework by that date is therefore likely, but nobody confirmed it. Untested proposal: bend U4 pin 12 out of its socket and connect it to BC1 pin A57 (`BUS6`).

## Workaround

None.

## Verification

- U4 pins 12 and 13 share `/BUS5` in the gerbers at `61b65db`. They are separate in the schematic at `969ca3d`.
- The log values are in `periphery/test_19_jan/interface_2.csv` and `periphery/test_19_jan/interface_13.csv`.
