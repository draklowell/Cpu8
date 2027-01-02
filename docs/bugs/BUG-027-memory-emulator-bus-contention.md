# BUG-027: Memory emulator drives the data bus against the CPU

| Field          | Value                                                                                                  |
| -------------- | ------------------------------------------------------------------------------------------------------ |
| Status         | Open                                                                                                   |
| Severity       | Critical                                                                                               |
| Modules        | Periphery firmware, with effects on interface                                                          |
| Parts and nets | `periphery/periphery.ino`, interface U4 (74LS245) pins 2 to 9, `DATA0` to `DATA7` on PAD2 pins 4 to 11 |
| Reported       | 2026-12-31, found in the captures of 2026-01-19                                                        |
| Related        | [BUG-028](BUG-028-transceiver-turnaround.md)                                                           |

## Affected components

| Component  | State        | Affected from          | Affected until |
| ---------- | ------------ | ---------------------- | -------------- |
| Logisim    | Not affected |                        |                |
| Schematics | Not affected |                        |                |
| PCB        | Not affected |                        |                |
| Periphery  | Affected     | `4e932b4` (2026-01-07) |                |

The CPU signals the end of a read correctly with `~{MemRead}`. The fault is in the Arduino firmware that replaces the memory.

## Description

After a read, `dataWrite()` leaves the Arduino data pins as outputs. The firmware returns them to inputs only when it sees a write operation at the rising edge of `~{CLK}`. This edge is in the middle of the write step.

The CPU enables U4 as a driver at the start of the write step. Both sides drive the bus for half a clock period in every write that follows a read. Every opcode fetch is a read, so this applies to every memory write.

Run 13 of 2026-01-19 shows it for `st [0x4000], ac` with `AC` = `0x74`:

| Half of the write step | Internal bus | External bus               |
| ---------------------- | ------------ | -------------------------- |
| First, 249 ms          | `0x74`       | `0x40`, the last byte read |
| Second, 245 ms         | `0x74`       | `0x74`                     |

Three lines have opposite levels in the first half. The Arduino wins. Run 11 shows the same with `0x00` and `0x70`.

## Impact

- Up to eight outputs of U4 and of the Arduino, or of a transceiver between them, are shorted against each other for half a clock. At 1 Hz this lasts 500 ms.
- The SN74LS245 datasheet specifies a short-circuit current of 40 to 225 mA for one output and at most one second. An ATmega pin is rated for at most 40 mA. The parts can be damaged.
- The additional current disturbs the supply and ground of interface.
- The stored value is correct, because the firmware releases the bus before it reads the data.

## Fix

### Logisim

Not required.

### Schematics

Not required.

### PCB

Not required.

### Periphery

Not fixed. Proposal, not implemented: call `dataSetInput(true)` in every pass of the main loop in which `not_read` is high. At least two steps lie between a read and the next write, so the bus is free in time if one loop pass is shorter than a step. For faster clocks, let `~{MemRead}` control the output enable of an external buffer directly.

### Physical board rework

Not recorded. Untested proposal: series resistors of 330 ohm in the eight data lines at PAD2 limit the current to about 15 mA per line.

## Workaround

Use the series resistors above.

## Verification

- The firmware was read in every revision since `4e932b4`. All keep the pins as outputs after a read.
- The bus values were taken from `debug_13.csv`, `interface_13.csv` and `interface_11.csv` in `periphery/test_19_jan`. `~{MemWrite}` was low in both halves of the step.
- The current was not measured. The wiring between the Arduino and PAD2 is not documented. The firmware has pins for the direction and enable of a transceiver, but a transceiver would be held in the wrong direction in the same way.
- The current limit for the SN74LS245 comes from its [datasheet](https://www.ti.com/lit/ds/symlink/sn74ls245.pdf). The ATmega limit was not checked against a datasheet here.
