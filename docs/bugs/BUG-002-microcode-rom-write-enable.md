# BUG-002: Microcode ROM write enable is tied to GND

| Field          | Value                                                                            |
| -------------- | -------------------------------------------------------------------------------- |
| Status         | Open                                                                             |
| Severity       | Critical                                                                         |
| Modules        | core_2, core_3                                                                   |
| Parts and nets | TABLE7 and TABLE8 on core_2, TABLE1 to TABLE6 on core_3 (28C256), pin 27 (`/WE`) |
| Reported       | 2026-01-07, `4e932b4`                                                            |
| Related        | None                                                                             |

## Affected components

| Component  | State        | Affected from          | Affected until         |
| ---------- | ------------ | ---------------------- | ---------------------- |
| Logisim    | Not affected |                        |                        |
| Schematics | Fixed        | `406939b` (2025-10-23) | `4e932b4` (2026-01-07) |
| PCB        | Affected     | `ab4bd2e` (2025-11-07) |                        |

Logisim ROM components have no write enable pin. The error started in the older `main_hub` schematic. The current boards have it since `ab4bd2e` for core_2 and `1a9d9aa` for core_3, both from 2025-11-07.

## Description

Pin 27 (`/WE`, active low) of all eight 28C256 chips is connected to GND. Reading requires `/WE` high. Pin 20 (`/CS`) is also on GND, so each chip is always selected and always has write enabled.

## Impact

- The selected ROM does not meet the read condition of the datasheet, so the CPU cannot be expected to run reliably. Its `/OE` is low, which inhibits writing. The captures show that instructions ran, on boards whose rework state is unknown.
- When `/OE` (pin 22) is high, the chip meets the conditions for a write cycle. `STATE15` and `STATE16` are complementary, so half of the ROMs are in this state at any time. Without a pending interrupt these are TABLE1, TABLE3, TABLE5 and TABLE7. The stored microcode can be corrupted.
- Reprogram and verify the ROMs if they were powered on an unmodified board.

## Fix

### Logisim

Not required.

### Schematics

Fixed in `4e932b4`. Pin 27 moved from GND to VCC on TABLE1 to TABLE8. No parts were added.

### PCB

Not fixed. Pin 27 must move from GND to VCC on all eight footprints.

### Physical board rework

Not recorded. The boards executed `nop`, `ldi`, `inc`, `st` and `hlt` in January 2026, which suggests that they were modified. This is not conclusive. These instructions use only the ROMs selected by `STATE15` = 1 (TABLE2, TABLE4, TABLE6 and TABLE8). Their `/OE` is low, which inhibits writing even with `/WE` low. Untested proposal: bend pin 27 of each ROM out of its socket and connect it to pin 28 (VCC).

## Workaround

None.

## Verification

- Pin 27 is on GND in the layouts and gerbers at `61b65db`, and on VCC in the schematics at `969ca3d`.
- Read and write conditions follow the 28C256 datasheet. Corruption was not observed or tested.
