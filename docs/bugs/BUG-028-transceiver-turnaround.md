# BUG-028: Interface transceiver reverses before it is disabled

| Field          | Value                                                                                             |
| -------------- | ------------------------------------------------------------------------------------------------- |
| Status         | Open                                                                                              |
| Severity       | Low                                                                                               |
| Modules        | interface                                                                                         |
| Parts and nets | U2 (74LS00), U4 (74LS245) pins 1 (DIR) and 19 (`/OE`)                                             |
| Reported       | 2026-12-31, found while checking the bus drivers for overlap                                      |
| Related        | [BUG-004](BUG-004-interface-d5-d6-short.md), [BUG-027](BUG-027-memory-emulator-bus-contention.md) |

## Affected components

| Component  | State        | Affected from          | Affected until |
| ---------- | ------------ | ---------------------- | -------------- |
| Logisim    | Not affected |                        |                |
| Schematics | Affected     | `8ca95f2` (2025-10-31) |                |
| PCB        | Affected     | `8ca95f2` (2025-10-31) |                |

Logisim uses separate buffers for each direction and has no gate delay. The older `12d6efa` interface used a different circuit with a 74LS02 and was not evaluated.

## Description

U2 pin 3 is high during memory reads and interrupt acknowledge. It controls the direction of U4 directly. The output enable is derived from the same signal through three more gates (U2 pins 6, 11 and 8).

At the end of a read the direction therefore changes first. U4 stays enabled for three more gate delays, 29 ns typical and 45 ns maximum. In this time it can drive the internal bus out to PAD2, while the memory still drives the same lines.

## Impact

- A short current pulse at the end of each memory read, on up to eight lines. It adds noise to the supply of interface.
- No wrong data is expected. The CPU has already stored the byte, and the bus settles long before the next clock edge.
- The outputs of a 74LS245 need about 27 ns to turn on, so the real overlap is only a few nanoseconds.

## Fix

### Logisim

Not required.

### Schematics

Not fixed. Proposal for the next revision, not implemented: derive the direction from the write strobe. Connect U4 pin 1 to `~{MemWrite}` instead of U2 pin 3. The direction is then "memory to CPU" in all steps except writes and does not change at the end of a read.

| Pin        | Current net | New net       |
| ---------- | ----------- | ------------- |
| U4.1 (DIR) | U2.3        | `~{MemWrite}` |

At the end of a write the direction would then change two gate delays before U4 is disabled. The memory does not drive the bus at that time, so nothing opposes U4 on that side.

### PCB

Not fixed. The layout needs the same change.

### Physical board rework

Not recommended for this fault alone.

## Workaround

Not required. The series resistors of BUG-027 also limit this current.

## Verification

- The nets of U2 and U4 were read from the layout at `61b65db` and the tracked netlist at `adfa052`. The layout at `8ca95f2` has the same nets on U4 pins 1 and 19 and U2 pins 3 and 8. The schematic was not traced separately at that commit.
- The delays come from the [SN74LS00](https://www.ti.com/lit/ds/symlink/sn74ls00.pdf) and [SN74LS245](https://www.ti.com/lit/ds/symlink/sn74ls245.pdf) datasheets. The datasheet does not specify the delay after a direction change.
- Nothing was measured.
