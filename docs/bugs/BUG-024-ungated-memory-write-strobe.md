# BUG-024: Memory write strobe is not gated by the clock

| Field          | Value                                                                                                     |
| -------------- | --------------------------------------------------------------------------------------------------------- |
| Status         | Open                                                                                                      |
| Severity       | High                                                                                                      |
| Modules        | core_1, interface                                                                                         |
| Parts and nets | core_1 DECODER1 (74LS154) pin 2, `~{MemoryReader}` on BC1 pin A14, interface `~{MemWrite}` on PAD2 pin 12 |
| Reported       | 2026-12-31, found while checking decoder outputs that leave the CPU                                       |
| Related        | [BUG-006](BUG-006-instruction-register-clock-hazard.md), [BUG-021](BUG-021-clock-input-conditioning.md)   |

## Affected components

| Component  | State        | Affected from          | Affected until |
| ---------- | ------------ | ---------------------- | -------------- |
| Logisim    | Not affected |                        |                |
| Schematics | Affected     | `5944153` (2025-11-07) |                |
| PCB        | Affected     | `5944153` (2025-11-07) |                |

Logisim has no EEPROM access time and no difference between EEPROMs. The microcode is correct for a memory that samples the strobe once per clock.

## Description

The external write strobe is the direct output of DECODER1. Nothing limits it to the part of the clock in which the address and data are stable. This causes two faults with memory that reacts to the strobe level, such as an asynchronous SRAM.

**Spurious pulses.** While the EEPROM outputs change, the decoder can see intermediate codes. Code `0x01` is memory write. The most frequent case is every opcode fetch:

| Load code            | Bit 4 (TABLE6) | Bits 3 to 0 (TABLE2) | Target               |
| -------------------- | -------------- | -------------------- | -------------------- |
| Before, `0x11`       | 1              | 0001                 | Address low          |
| Intermediate, `0x01` | 0              | 0001                 | **Memory write**     |
| After, `0x0F`        | 0              | 1111                 | Instruction register |

The intermediate code appears when TABLE6 is faster than TABLE2.

**Address change during the write.** Push steps decrement the address at the same clock edge that ends the step. The address counters react in about 50 ns. The strobe ends only after the step counter, the EEPROM (up to 150 to 350 ns) and the decoder have reacted. The memory therefore sees the old data at other addresses. For a push at `0x4010` the sequence is `0x4010`, `0x401F`, `0x400F`, because the low counter changes before the next one.

## Impact

- Spurious pulses can overwrite the byte at the current address. During a fetch this is the program itself, if it is in RAM.
- Every push, call and interrupt entry also writes to the next lower address. This location is normally free.
- At a 16-byte boundary, a push can also overwrite a byte 15 addresses higher, which can be valid stack data. This pulse is short, about 20 ns, and depends on the memory.
- The Arduino memory in `periphery/periphery.ino` samples once per clock and is not affected. The fault appears when a real SRAM or a memory-mapped device is connected.

## Fix

### Logisim

Not required.

### Schematics

Not fixed. Proposal, not implemented: make the external strobe active only while CLK is low. Add one 74LS00 on interface.

| 74LS00 pin        | Connection                                  |
| ----------------- | ------------------------------------------- |
| 1, 2              | `~{MemWrite}` (BC1.A14)                     |
| 3, 4              | Connected together                          |
| 5                 | `~{Clk}` (BC1.B73)                          |
| 6                 | PAD2.12, which is disconnected from BC1.A14 |
| 9, 10, 12, 13, 14 | VCC                                         |
| 7                 | GND                                         |

U2 pin 13 stays on `~{MemWrite}`. The strobe then ends one gate delay after the rising edge of CLK, before the address counters react. The high phase of CLK must be longer than the EEPROM and decoder delay.

### PCB

Not fixed. The interface layout has no free gate.

### Physical board rework

Not recorded. Untested proposal: put the 74LS00 above on the adapter between PAD2 and the memory. PAD2 provides both signals on pins 2 and 12.

## Workaround

Use a memory that samples the strobe at the rising edge of `~{CLK}`, as the Arduino does.

## Verification

- DECODER1 pin 2 connects only to BC1 pin A14 in the layout at `61b65db` and in the tracked netlist. On interface the net reaches PAD2 pin 12 and U2 pin 13.
- In the microcode at `adfa052`, code `0x01` lies between the old and new load code in at least one step of 221 of 222 instructions. The exception is `hlt`.
- **Pulses:** in a scratch copy of the netlist simulator, TABLE6 was made 45 ns faster than TABLE2. 95 clocks then contained 20 pulses of 30 ns, 11 of them at opcode fetches and 9 at other load changes. With a difference of 15 ns, with equal delays and with a slower TABLE6 there was none.
- **Address change:** the simulator shows the sequence above while the strobe is low. The final registers and sampled writes stay correct.
- **Proposal:** the gated strobe was evaluated from the simulated signals. All five writes remained, each half a clock long, without an address change and without spurious pulses. The added chip itself was not simulated.
- The simulator delays are estimates. The access times of the installed EEPROMs are unknown, and nothing was measured on a real board.
