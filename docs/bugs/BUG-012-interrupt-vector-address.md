# BUG-012: Interrupt entry reads both vector bytes from one address

| Field          | Value                                                                                                 |
| -------------- | ----------------------------------------------------------------------------------------------------- |
| Status         | Fixed                                                                                                 |
| Severity       | High                                                                                                  |
| Modules        | Microcode                                                                                             |
| Parts and nets | `inth` in `microcode/generate.py`, address increment (image 3, bit 3)                                 |
| Reported       | 2026-12-30, found while comparing the microcode with Logisim                                          |
| Related        | [BUG-013](BUG-013-interrupt-enable-flip-flop.md), [BUG-014](BUG-014-interrupt-constant-not-driven.md) |

## Affected components

| Component  | State        | Affected from          | Affected until         |
| ---------- | ------------ | ---------------------- | ---------------------- |
| Logisim    | Fixed        | `5fc4984` (2025-10-05) | `5decbf2` (2026-12-30) |
| Schematics | Not affected |                        |                        |
| PCB        | Not affected |                        |                        |
| Microcode  | Fixed        | `5fc4984` (2025-10-05) | `5decbf2` (2026-12-30) |

Logisim was affected through its embedded ROM contents, which matched the generated microcode at `5fc4984` and `e0c78b1`. The boards are affected only through the programmed ROMs. ROMs programmed from microcode before `5decbf2` still contain the bug. The emulator does not implement interrupts.

Older microcode used a different scheme. It loaded the low byte from the device and used the constant 0x1C as the high byte.

## Description

After pushing `PC`, `inth` sets the address register to 0x1C00 plus the interrupt code. It then loads `PCH` and `PCL` from memory. Before the fix, no step incremented the address register in between, so both loads read the same byte. All other word reads in the microcode increment the address after the first byte.

## Impact

With the old microcode:

- A handler can only start at an address with two equal bytes, such as 0x1212.
- A normal vector table sends the CPU to a wrong address on every interrupt. The failure is constant.
- Direct execution of opcode 0x1C has the same fault.

## Fix

### Logisim

Fixed in `5decbf2`. In the ROM at (530,1080) of `InstructionDecoder`, which holds `rom3.bin`, 16 words changed from 0x03 to 0x0B. This sets bit 3, the address increment. The words are step 6 of `inth` (0x1C) in all 16 flag and interrupt contexts, counted from 0. All other words are unchanged.

### Schematics

Not required.

### PCB

Not required.

### Microcode

Fixed in `5decbf2`. The step of `inth` that loads `PCH` increments the address register. The generated images differ from the previous ones only in the same 16 words of `rom3.bin`. `inth` still takes 11 cycles.

The vector is big endian, like all other words. Each vector uses two bytes, so the interrupt codes of different devices must be at least two apart. With code 0xFF the second byte is read from 0x1D00.

### Physical board rework

Not recorded. Run `make microcode` and reprogram the ROMs that hold `rom3.bin`, which is also written as the halves `table6.bin` and `table7.bin`. Both halves changed. No wiring changes are needed for this bug. Interrupts on the boards also need BUG-013 and BUG-014 fixed.

## Workaround

With the old ROM contents, place each handler, or a `jmp` to it, at an address with two equal bytes and store that byte at 0x1C00 plus the code.

## Verification

- Before and after the fix, Logisim circuit `CPU` was run with interrupt requests at different clocks for all 222 opcodes and matched the microcode model in every clock. The known contention of BUG-015 was excluded.
- With code 0x10 and the bytes 12 34 at 0x1C10, `PC` became 0x1212 in Logisim before the fix and becomes 0x1234 after it. Vectors at the codes 0x12 and 0xFE are correct as well.
- After the fix, Logisim 4.0.0 ran a complete interrupt. The handler was entered, `ret` continued the interrupted program and `SP` had its previous value. The request was removed at `IntAck`.
- `tests/test_interrupt_microcode.py` runs the vector steps of the generated control words in all contexts. It fails without the fix.
- The netlist simulator does not supply an interrupt code, so interrupt entry was not simulated for the boards. No board was tested.
