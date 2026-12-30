# BUG-012: Interrupt entry reads both vector bytes from one address

| Field          | Value                                                                                                 |
| -------------- | ----------------------------------------------------------------------------------------------------- |
| Status         | Open                                                                                                  |
| Severity       | High                                                                                                  |
| Modules        | Microcode                                                                                             |
| Parts and nets | `inth` in `microcode/generate.py`, address increment (image 3, bit 3)                                 |
| Reported       | 2026-12-30, found while comparing the microcode with Logisim                                          |
| Related        | [BUG-013](BUG-013-interrupt-enable-flip-flop.md), [BUG-014](BUG-014-interrupt-constant-not-driven.md) |

## Affected components

| Component  | State        | Affected from          | Affected until |
| ---------- | ------------ | ---------------------- | -------------- |
| Logisim    | Affected     | `5fc4984` (2025-10-05) |                |
| Schematics | Not affected |                        |                |
| PCB        | Not affected |                        |                |
| Microcode  | Affected     | `5fc4984` (2025-10-05) |                |

Logisim is affected through its embedded ROM contents, which match the generated microcode at `5fc4984` and `e0c78b1`. The boards are affected only through the programmed ROMs. The emulator does not implement interrupts.

Older microcode used a different scheme. It loaded the low byte from the device and used the constant 0x1C as the high byte.

## Description

After pushing `PC`, `inth` sets the address register to 0x1C00 plus the interrupt code. It then loads `PCH` and `PCL` from memory. No step increments the address register in between, so both loads read the same byte. All other word reads in the microcode increment the address after the first byte.

## Impact

- A handler can only start at an address with two equal bytes, such as 0x1212.
- A normal vector table sends the CPU to a wrong address on every interrupt. The failure is constant.
- Direct execution of opcode 0x1C has the same fault.

## Fix

### Logisim

Not fixed. Load the ROM contents generated from the corrected microcode. Invert bits 3 and 4 of image 2 first, see [datapath-control.md](../../.artifacts/architecture/datapath-control.md#control-store).

### Schematics

Not required.

### PCB

Not required.

### Microcode

Not fixed. Proposal: set `address_increment=1` in the step that loads `PCH`. Then run `make microcode` and reprogram the ROMs. The vector is big endian, like all other words. Interrupt codes must be two apart, because each vector then uses two bytes.

### Physical board rework

Not recorded. Only the microcode ROMs need reprogramming.

## Workaround

Place each handler, or a `jmp` to it, at an address with two equal bytes and store that byte at 0x1C00 plus the code.

## Verification

- Logisim circuit `CPU` was run with interrupt requests at four different clocks for all opcodes and matched the microcode model in every clock.
- With code 0x10 and the bytes 12 34 at 0x1C10, `PC` becomes 0x1212 instead of 0x1234.
- The proposal gives 0x1234 in the microcode model with a scratch copy of the generator. It was not run in Logisim or on a board.
- The netlist simulator does not supply an interrupt code, so interrupt entry was not simulated for the boards.
