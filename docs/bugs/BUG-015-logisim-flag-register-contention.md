# BUG-015: Logisim flag register drives constants against the bus

| Field          | Value                                                                         |
| -------------- | ----------------------------------------------------------------------------- |
| Status         | Open                                                                          |
| Severity       | Medium                                                                        |
| Modules        | Logisim circuit `FlagRegister`                                                |
| Parts and nets | 5-bit constant at (280,510), input buffer at (300,570), splitter at (330,480) |
| Reported       | 2026-12-30, found while comparing Logisim with the microcode                  |
| Related        | [BUG-018](BUG-018-logisim-flags-input-pin.md)                                 |

## Affected components

| Component  | State        | Affected from          | Affected until |
| ---------- | ------------ | ---------------------- | -------------- |
| Logisim    | Affected     | `2f3b4f7` (2025-10-05) |                |
| Schematics | Not affected |                        |                |
| PCB        | Not affected |                        |                |

The boards select the register input with separate bus buffers on core_2 and store all eight bits. `84c7ac7` has no constant in this circuit.

## Description

The input of the 8-bit register comes from two sources: the data bus through a controlled buffer, and the ALU flags on bits 5 to 7. A constant 0 supplies bits 0 to 4 for the ALU case. The constant has no enable, so it also drives while the bus buffer is active. A bus byte with any of the bits 0 to 4 set then has two different drivers on that bit.

## Impact

- This affects every load of `fr` from the bus: `ldi-fr`, `ld-fr`, `ldx-fr`, `pop-fr` and the six `mov-fr` instructions.
- Bits 0 to 4 of the register become error values if the byte has 1 in those bits. The flags in bits 5 to 7 load correctly in Logisim 4.0.0, so conditions still work. In 3.8.0 and 3.9.0 they fail as well, see BUG-018.
- A later `mov` from `fr`, `push-fr`, `st` or `stx` with `fr` puts the error values on the data bus and into other registers or memory.
- Bytes with bits 0 to 4 equal to 0 load correctly. `push-fr` followed by `pop-fr` is safe if the flags were set by the ALU.

## Fix

### Logisim

Not fixed. Proposal: enable the constant with `Update`, for example through a second controlled buffer, or select between bus and flags with a multiplexer. The boards store bits 0 to 4 when `fr` is loaded from the bus. Copy this behaviour to keep both models equal.

### Schematics

Not required.

### PCB

Not required.

### Physical board rework

Not required.

## Workaround

Load `fr` only with values that have bits 0 to 4 cleared.

## Verification

- The circuit was traced in `logisim/main.circ` at `969ca3d` and at the older commits named above.
- In Logisim 4.0.0, loading a byte with low bits set gives an error value on those bits. An example is 000EEE00 before `intd`, where E marks an error.
- `FlagRegister` passed 7 load, hold and reset vectors in Logisim 5.1.0 with the flags on bits 5 to 7.
- All other registers and signals matched the microcode model for all 222 opcodes. This was the only difference.
