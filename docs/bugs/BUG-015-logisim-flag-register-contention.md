# BUG-015: Logisim flag register drives constants against the bus

| Field          | Value                                                            |
| -------------- | ---------------------------------------------------------------- |
| Status         | Fixed                                                            |
| Severity       | Medium                                                           |
| Modules        | Logisim circuit `FlagRegister`                                   |
| Parts and nets | 5-bit constant, input buffer at (300,570), splitter at (330,480) |
| Reported       | 2026-12-30, found while comparing Logisim with the microcode     |
| Related        | None                                                             |

## Affected components

| Component  | State        | Affected from          | Affected until         |
| ---------- | ------------ | ---------------------- | ---------------------- |
| Logisim    | Fixed        | `2f3b4f7` (2025-10-05) | `0ac42d8` (2026-12-30) |
| Schematics | Not affected |                        |                        |
| PCB        | Not affected |                        |                        |

The boards select the register input with separate bus buffers on core_2 and store all eight bits. `84c7ac7` has no constant in this circuit.

## Description

The input of the 8-bit register comes from two sources: the data bus through a controlled buffer, and the ALU flags on bits 5 to 7. A constant 0 supplies bits 0 to 4 for the ALU case. The constant had no enable, so it also drove while the bus buffer was active. A bus byte with any of the bits 0 to 4 set then had two different drivers on that bit.

![FR input during ldi fr, 0xFF before and after the fix](assets/BUG-015-flag-register.svg)

## Impact

Without the fix:

- This affects every load of `fr` from the bus: `ldi-fr`, `ld-fr`, `ldx-fr`, `pop-fr` and the six `mov-fr` instructions.
- Bits 0 to 4 of the register become error values if the byte has 1 in those bits. The flags in bits 5 to 7 load correctly, so conditions still work.
- A later `mov` from `fr`, `push-fr`, `st` or `stx` with `fr` puts the error values on the data bus and into other registers or memory.
- Bytes with bits 0 to 4 equal to 0 load correctly. `push-fr` followed by `pop-fr` is safe if the flags were set by the ALU.

## Fix

### Logisim

Fixed in `0ac42d8`. A second controlled buffer in `FlagRegister` connects the constant only while `Update` is active, that is, when the ALU writes the flags.

| Item                         | Old                              | New                                   |
| ---------------------------- | -------------------------------- | ------------------------------------- |
| Constant 0, 5 bits           | (280,510), wired to the splitter | (210,540), wired to the new buffer    |
| Controlled buffer, 5 bits    | None                             | (280,530), facing north               |
| Enable of the new buffer     | None                             | (290,540), wired to `Update`          |
| Bits 0 to 4 after a bus load | Error value for bits that are 1  | Stored from the bus, as on the boards |

An ALU operation still clears bits 0 to 4. The microcode never activates `FromD` and `Update` in the same step.

### Schematics

Not required.

### PCB

Not required.

### Physical board rework

Not required.

## Workaround

Without the fix, load `fr` only with values that have bits 0 to 4 cleared.

## Verification

- The circuit was traced in `logisim/main.circ` at `969ca3d` and at the older commits named above.
- In Logisim 4.0.0, loading a byte with low bits set gave an error value on those bits before the fix. An example is 000EEE00 before `intd`, where E marks an error.
- `FlagRegister` passed 7 load, hold and reset vectors in Logisim 5.1.0 with the flags on bits 5 to 7.
- Before the fix, all other registers and signals matched the microcode model for all 222 opcodes. This was the only difference.
- In Logisim 4.0.0, `ldi fr` followed by `mov xh, fr` was run with all 256 values. After the fix all 256 are correct, before the fix only the 8 values with bits 0 to 4 cleared.
- After the fix, all 222 opcodes match the microcode model in every clock, including `FR` bits 0 to 4, with two random states per opcode.
- `tests/test_logisim_flag_register.py` checks the wiring of the constant and its buffer. It fails without the fix.
