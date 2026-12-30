# BUG-017: Program counter count-down input is open

| Field          | Value                                                              |
| -------------- | ------------------------------------------------------------------ |
| Status         | Open                                                               |
| Severity       | Low                                                                |
| Modules        | program_counter                                                    |
| Parts and nets | U4 (74HC193) pin 4 (DOWN)                                          |
| Reported       | 2026-12-30, found while checking the boards against the datasheets |
| Related        | None                                                               |

## Affected components

| Component  | State        | Affected from          | Affected until |
| ---------- | ------------ | ---------------------- | -------------- |
| Logisim    | Not affected |                        |                |
| Schematics | Affected     | `81896a6` (2025-11-02) |                |
| PCB        | Affected     | `81896a6` (2025-11-02) |                |

The Logisim program counter has no separate count-down input. The microcode is not involved.

The first schematic (`fc8da2f`, 2025-10-31) drove this pin from a decrement control. `81896a6` removed the decrement function and left the pin open with a no-connect flag. All later revisions of `pc.kicad_pcb` and the gerbers at `61b65db` have the open pin.

## Description

U4 holds bits 0 to 3 of `PC`. It counts up when `/CPu` on pin 5 (UP) goes high. The 74HC193 counts up only while DOWN is high. On the board, pin 4 has a pad but no track, so its level is undefined.

The TI logic diagram shows the reason. One NAND gate combines UP and DOWN into the clock of all four flip-flops. While DOWN is low, a pulse on UP does not reach them. A rising edge on DOWN while UP is high is a count-down clock.

| UP (pin 5)  | DOWN (pin 4) | Action of U4 |
| ----------- | ------------ | ------------ |
| Rising edge | High         | Count up     |
| Rising edge | Low          | No count     |
| High        | Rising edge  | Count down   |

DOWN of U5, U2 and U3 is driven by the borrow output of the previous counter. In the stack pointer, U4 pin 4 is driven by `/CPd`. Only U4 of the program counter is open.

Datasheets:

- [Texas Instruments SN74HC193, SCLS122D](https://www.ti.com/lit/ds/symlink/sn74hc193.pdf): page 2 (counting direction), page 3 (logic diagram), page 5, note 3 (all unused inputs must be held at VCC or GND).
- [Texas Instruments CD74HC193, SCHS163F](https://www.ti.com/lit/ds/symlink/cd74hc193.pdf): page 2, truth table (count up requires DOWN high).
- [Texas Instruments SN74LS193, SDLS074](https://www.ti.com/lit/ds/symlink/sn74ls193.pdf): page 1. The LS part has the same pinout and the same rule.

## Impact

No functional effect was observed. The machine counted correctly in all captures from January 2026, see Verification. The open pin is a design rule violation and a possible cause of intermittent faults.

The effect depends on the logic family of U4, which is not recorded:

| Family | Level of an open input                                                                                                                                                     | Expected result                      |
| ------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------ |
| 74LS   | High. The input sources current (SDLS074, page 8: up to 0.4 mA at 0.4 V).                                                                                                  | `PC` counts, with less noise margin  |
| 74HC   | Undefined. The input only leaks, up to 1 µA over temperature in either direction (SCLS122D and SCHS163F). SCLS122D, page 5, note 3 requires every unused input to be tied. | `PC` counts while the pin stays high |

If the pin of a 74HC193 floats low, `PC` does not count. If it then rises while UP is high, `PC` is decremented once. Loading `PC` by jumps, calls and returns is not affected.

## Fix

### Logisim

Not required.

### Schematics

Not fixed. Proposal, not implemented: remove the no-connect flag and connect U4 pin 4 to VCC. No parts are added.

| Pin         | Current net | New net |
| ----------- | ----------- | ------- |
| U4.4 (DOWN) | Unconnected | VCC     |

### PCB

Not fixed. The layout needs a track from U4 pin 4 to VCC.

### Physical board rework

Not recorded. Untested proposal: solder a wire on the bottom side from U4 pin 4 to U4 pin 16 (VCC). U4 does not have to be removed from its socket.

## Workaround

None in software.

## Verification

- The gerbers at `61b65db` name U4 pin 4 `unconnected-(U4-DOWN-Pad4)`. In the layout at `61b65db` and at `ca51cf4` this net contains one pad and no track or via.
- The schematic at `ca51cf4` has a no-connect flag at the pin. `simulator/netlists/program_counter.frp` has no net for it.
- Pin 4 was read in every tracked revision of `pc.kicad_pcb` since `81896a6`.
- The unconnected inputs of all eight boards were listed. The only others are on the unused half of core_1 U3 (74LS109).
- The action table was derived from the datasheets.
- The captures in `periphery/` contain the `PC` increment signal and the internal bus, on which `PC` low appears during each fetch. Of the increments that a script could compare, 222 in 14 captures advanced `PC` low by exactly the number of clocks with an active increment. This includes carries out of U4, for example from 0x0F to 0x10.
- The script reported 39 other cases. In 38 of them the next sampled byte was 0. The cases that began at `PC` = 0 were read by hand: the step counter skipped a step and the sample was `PC` high, or the CPU had been reset. The remaining case, on 20 January, changed `PC` from 0x0004 to 0x02CB. The high byte changed as well, so it is not a count error of U4. Its cause is unknown.
- Several captures of 16 and 19 January read the same external address repeatedly. `PC` low still advances on the internal bus in them, so the address register was not loaded. This is not an effect of the open pin.
- These captures use a slow clock and cover 16 to 20 January. They do not exclude a fault at another speed, temperature or with another chip. A wire added by hand would give the same result.
- The level of the pin was not measured. The test is a voltmeter with high input impedance on U4 pin 4, and the marking on U4 gives the family.
- The simulator model of the 74193 treats an unconnected count input as high, which matches the captures. A connected input that is low blocks counting.
