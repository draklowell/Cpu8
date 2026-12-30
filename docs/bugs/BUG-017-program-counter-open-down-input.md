# BUG-017: Program counter count-down input is open

| Field          | Value                                                              |
| -------------- | ------------------------------------------------------------------ |
| Status         | Open                                                               |
| Severity       | High                                                               |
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

- While the pin floats low, `PC` does not count. The CPU reads the same byte again instead of the next opcode or operand.
- Each time the pin drifts from low to high while UP is high, `PC` is decremented once.
- Every instruction uses the `PC` increment, so any program can fail.
- The failure can be intermittent. It depends on leakage, noise and the installed chip. The CPU works while the pin floats high.
- Loading `PC` by jumps, calls and returns is not affected.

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
- The netlist simulator does not show this bug. Its 74193 model counts up without checking the other count input.
- The level of the pin and the installed logic family are unknown. Nothing was measured on a real board, and no failure was observed.
