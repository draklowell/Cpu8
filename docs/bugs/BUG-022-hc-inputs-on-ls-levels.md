# BUG-022: 74HC inputs are driven with LS logic levels

| Field          | Value                                                                                   |
| -------------- | --------------------------------------------------------------------------------------- |
| Status         | Open                                                                                    |
| Severity       | High                                                                                    |
| Modules        | program_counter, stack_pointer                                                          |
| Parts and nets | U1 (74HC00), U2 to U5 (74HC193), U6 and U7 (74HC245) on both boards                     |
| Reported       | 2026-12-31, found while checking the logic levels of all nets                           |
| Related        | [BUG-020](BUG-020-pulse-gate-delay-width.md), [BUG-023](BUG-023-alu-select-overload.md) |

## Affected components

| Component  | State        | Affected from          | Affected until |
| ---------- | ------------ | ---------------------- | -------------- |
| Logisim    | Not affected |                        |                |
| Schematics | Affected     | `81896a6` (2025-11-02) |                |
| PCB        | Affected     | `87b384f` (2025-11-04) |                |

Logisim has no voltage levels. The first version of both schematics (`fc8da2f`, 2025-10-31) used LS parts and did not have this fault.

## Description

Both boards specify 74HC parts. All other boards use 74LS logic and 28C256 EEPROMs. A 74HC input needs a higher voltage for a logic 1 than these outputs guarantee.

| Level                                   | Voltage       |
| --------------------------------------- | ------------- |
| Required by 74HC, VCC 4.5 V             | 3.15 V        |
| Required by 74HC, VCC 5 V               | 3.5 V         |
| Guaranteed by 74LS00, 74LS02 and 74LS04 | 2.7 V         |
| Guaranteed by 74LS245                   | 2.4 V at 3 mA |
| Guaranteed by AT28C256                  | 2.4 V         |

The high level misses the requirement by at least 0.45 V. Typical LS outputs reach about 3.4 V, so many chips work without any guaranteed margin.

| Board           | Affected input pins                   | Driver                     |
| --------------- | ------------------------------------- | -------------------------- |
| program_counter | U1.12 (`PCINC`)                       | EEPROM on core_3           |
| program_counter | U1.4, U1.9 (`LPCL`, `LPCH`)           | 74LS04 on core_1           |
| stack_pointer   | U1.1, U1.12 (`SPDEC`, `SPINC`)        | EEPROMs on core_3          |
| stack_pointer   | U1.4, U1.9 (`LSPL`, `LSPH`)           | 74LS04 on core_1           |
| Both            | U1.5, U1.10 (`PULSE`)                 | 74LS02 or 74LS00 on core_2 |
| Both            | U6.19, U7.19 (output enables)         | 74LS154 on core_1          |
| Both            | U2 to U5 pins 1, 9, 10, 15 (data bus) | LS bus drivers             |

`~{CLK}` and `RESET` also reach HC inputs. Their level depends on the external driver.

Datasheets: [SN74HC193](https://www.ti.com/lit/ds/symlink/sn74hc193.pdf), [SN74HC00](https://www.ti.com/lit/ds/symlink/sn74hc00.pdf), [SN74LS04](https://www.ti.com/lit/ds/symlink/sn74ls04.pdf), [SN74LS245](https://www.ti.com/lit/ds/symlink/sn74ls245.pdf), [AT28C256](https://ww1.microchip.com/downloads/en/DeviceDoc/doc0006.pdf).

## Impact

- `PC` and `SP` can miss counts or loads, or load wrong bits. Any program can fail.
- LS outputs rise slowly in the range above 3 V. HC inputs therefore switch late, which shortens the `PULSE` of BUG-020 further.
- While no driver is active, the LS inputs hold the bus between the valid levels. HC inputs then draw additional supply current and can oscillate.
- The failure is intermittent. It depends on the chips, supply voltage, temperature and noise.

## Fix

### Logisim

Not required.

### Schematics

Not fixed. Proposal, not implemented: replace the parts with 74HCT00, 74HCT193 and 74HCT245. They have the same pinouts and accept 2.0 V as a logic 1. No nets change.

### PCB

Not fixed. The footprints and tracks can stay. Only the part values change.

### Physical board rework

Not recorded. The installed logic family is unknown. Read the markings of U1 to U7 on both boards first. If they are HC parts, replace them with HCT parts in the sockets.

## Workaround

None in software.

## Verification

- All nets of the eight boards were joined through the backplane, and the lowest guaranteed high level of the drivers was compared with the input requirement. Only these two boards have HC parts.
- The part values were read from the layouts at `61b65db` and the netlists at `adfa052`.
- No voltage was measured, and no failure was traced to this fault.
