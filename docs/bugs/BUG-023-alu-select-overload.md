# BUG-023: EEPROM outputs overloaded by the ALU select inputs

| Field          | Value                                                                                         |
| -------------- | --------------------------------------------------------------------------------------------- |
| Status         | Open                                                                                          |
| Severity       | Medium                                                                                        |
| Modules        | core_3, alu_hub                                                                               |
| Parts and nets | core_3 TABLE3 to TABLE6 (28C256), alu_hub U4 and U5 (74LS181) pins 3 to 6, `ALUS0` to `ALUS3` |
| Reported       | 2026-12-31, found while checking the DC load of all nets                                      |
| Related        | [BUG-022](BUG-022-hc-inputs-on-ls-levels.md)                                                  |

## Affected components

| Component  | State        | Affected from          | Affected until |
| ---------- | ------------ | ---------------------- | -------------- |
| Logisim    | Not affected |                        |                |
| Schematics | Affected     | `1a9d9aa` (2025-11-07) |                |
| PCB        | Affected     | `c2e6996` (2025-11-17) |                |

Logisim has no output current limits. `c2e6996` is the first core_3 layout with the present select nets.

## Description

The microcode EEPROMs drive the select inputs of both ALU slices directly. A 74LS181 select input is four LS loads.

| Signal     | EEPROM pins          | Load at 0.4 V | EEPROM rating |
| ---------- | -------------------- | ------------- | ------------- |
| `ALUS0`    | TABLE3.16, TABLE4.16 | 3.2 mA        | 2.1 mA        |
| `ALUS1`    | TABLE3.15, TABLE4.15 | 3.2 mA        | 2.1 mA        |
| `ALUS2`    | TABLE5.13, TABLE6.13 | 3.2 mA        | 2.1 mA        |
| `ALUS3`    | TABLE5.12, TABLE6.12 | 3.2 mA        | 2.1 mA        |
| `~{ALUCI}` | TABLE1.17, TABLE2.17 | 2.0 mA        | 2.1 mA        |

The select lines exceed the rating by about 50 percent. The carry line is within the rating with almost no reserve. No other EEPROM output is overloaded.

Datasheets: [DM74LS181](https://ece-classes.usc.edu/ee459/library/datasheets/DM74LS181.pdf) (1.6 mA per select input, 2.0 mA for the carry input), [AT28C256, DC characteristics](https://ww1.microchip.com/downloads/en/DeviceDoc/doc0006.pdf) (0.45 V at 2.1 mA).

## Impact

- The low level of the select lines is not guaranteed. It rises above 0.45 V and reduces the noise margin to the 0.8 V input limit.
- If a select bit is read as 1, the ALU executes a different function. Results and flags of ALU instructions are then wrong.
- Many EEPROMs can sink more than their rating, so the CPU can work with some chips and fail with others.

## Fix

### Logisim

Not required.

### Schematics

Not fixed. Proposal, not implemented: buffer `ALUS0` to `ALUS3` and `~{ALUCI}` on alu_hub with one 74LS244 or 74HCT244. Each input is then at most one small load for the EEPROM.

### PCB

Not fixed. The alu_hub layout has only two free NOR gates (U3) and needs the additional chip.

### Physical board rework

Not recorded. Untested proposal: bend pins 3 to 6 of U4 and U5 and pin 7 of U4 out of their sockets and connect them to the outputs of an added buffer. Its inputs connect to the freed socket contacts.

## Workaround

Measure the low level at U4 pins 3 to 6 during ALU steps. If it is above about 0.6 V, exchange the EEPROM.

## Verification

- The loads were added for every net across all eight boards, with the layouts at `61b65db`.
- The same check found the next highest load on the data bus. The 74HC245 drivers of program_counter and stack_pointer sink up to 6.4 mA at a 6 mA test condition. The excess is small and is not recorded as a bug.
- Nothing was measured. The manufacturer of the installed EEPROMs is unknown.
