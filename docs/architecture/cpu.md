# CPU architecture

Reconstructed from [main.circ](../../logisim/main.circ) and [generate.py](../../microcode/generate.py) on 2026-12-30 at commit `969ca3d`. Statements are verified unless marked otherwise. "Verified" means that the net was traced in the circuit and that the behaviour matched in simulation. Where the boards differ from Logisim, the text says so.

Defects are named by their BUG number in the [bug registry](../bugs/README.md).

Related: [datapath-control.md](datapath-control.md) for signals, [isa.md](isa.md) for instructions.

## Structure

One 8-bit tri-state bus (`DBus`) carries every transfer. Each clock cycle executes one microinstruction, which selects at most one bus driver and at most one load target. There is no pipeline. A separate 16-bit address register drives memory.

| Block                 | Logisim circuit       | Contents                                                                             |
| --------------------- | --------------------- | ------------------------------------------------------------------------------------ |
| Accumulator           | `Accumulator`         | `AC`, plus one-bit left and right shift paths on the bus output                      |
| Register file         | `RegisterFile`        | `XH`, `YL`, `YH`, `ZL`, `ZH`                                                         |
| Flag register         | `FlagRegister`        | `FR`, three flags                                                                    |
| Argument register     | `ArgumentRegister`    | `ARG` high and low, two 74273. Not visible to programs.                              |
| ALU                   | `ALU`                 | Two cascaded 74181. A input is `ARG` high, B input is `ARG` low.                     |
| Program counter       | `ProgramCounter`      | 16 bits, load per byte, increment                                                    |
| Stack pointer         | `StackPointer`        | 16 bits, load per byte, increment and decrement                                      |
| Address register      | `AddressRegister`     | 16 bits, load per byte, increment and decrement. Drives `Address` all the time.      |
| Instruction register  | `InstructionRegister` | Current opcode                                                                       |
| Step counter          | `StepCounter`         | 74161, microinstruction index 0 to 15                                                |
| Control store         | `InstructionDecoder`  | Four 64 KiB by 8 ROMs, two 5 to 32 decoders, interrupt enable flip-flop              |
| Interrupt constant    | `CPU`                 | `0x1C`, both the opcode of `inth` and the high byte of the vector address            |
| External bus coupling | `CPU`                 | `DataIn` drives `DBus` for `MR` or `IntAck`. `DBus` drives `DataOut` only with `MW`. |

`X` = `XH:AC`, `Y` = `YH:YL`, `Z` = `ZH:ZL`. The pairs exist only in microcode. Each byte is stored separately.

## Execution lifecycle

1. The control store address is formed from opcode, flags, step and interrupt state. It is combinational, so a control word is valid during the whole cycle.
1. The selected driver places a byte on `DBus`.
1. On the rising clock edge the target loads, counters count, and the step advances or clears.
1. The last three steps of every instruction fetch the next opcode: address high from `PC` high, address low from `PC` low, then `IR` from memory with `PC` increment and step clear.

An instruction therefore includes the fetch of its successor. At reset `IR` is `0x00`, so execution starts with one `nop` that fetches the byte at address 0.

## Clock

- One clock. All Logisim registers and counters load on the rising edge.
- Exception: `ArgumentRegister` uses `AND(FromD, Clk)` as clock. The step counter changes on the same rising edge, so the control word of the next step appears while the clock is still high and `ARG` can load half a cycle early. It loads again on the correct edge. `ARG` also takes a stray value when an opcode is fetched. No result was affected in Logisim. See BUG-006.
- On the boards every 74574 register uses such a gated clock. There the effect does change results. The instruction register has the same circuit. Its latch in the current schematic is the model for a fix (BUG-006).
- `Main` drives the RAM from a second, faster clock.

## Reset

`NotReset` is active low and asynchronous.

| State                                           | Logisim                                                | Boards (from netlists)                           | Emulator      |
| ----------------------------------------------- | ------------------------------------------------------ | ------------------------------------------------ | ------------- |
| `PC`, `SP`, address, step, `IR`                 | 0                                                      | 0                                                | `SP` `0xFFFF` |
| `AC`, `XH`, `YH`, `YL`, `ZH`, `ZL`, `FR`, `ARG` | 0                                                      | Undefined. 74574 has no clear input.             | 0             |
| Interrupt enable                                | Unchanged, enabled when the simulation starts, BUG-019 | Enabled only until the first clock edge, BUG-013 | Disabled      |

Programs should set `SP` before the first stack access and must not rely on register contents after reset.

## Halt and wait

- `NotHalt` = 0 stops the step counter. The control word of `hlt` does nothing else and is the same with a pending interrupt, so only reset leaves the halt state.
- `NotWait` = 0 also stops only the step counter. Registers, counters and memory writes keep working, so the current microinstruction is repeated in every wait cycle. Any step that increments `PC`, `SP` or the address counts once per wait cycle. For example, a wait cycle in the operand read of `ldi ac, 0x12` loads the next byte and advances `PC` once too often. On the boards the signal also reaches only the step counter control on `core_2`. No document states what the signal is for, so this is not registered as a bug.

## Interrupts

1. `IntReq` is active high and level sensitive. The control store sees `NAND(IntReq, enabled)`.
1. A pending interrupt is accepted only in the first fetch step. The step loads `IR` with `0x1C` and clears the step counter. `PC` still points to the next instruction. A request that arrives later in the fetch waits for the next instruction.
1. `inth` pushes `PC`, sets the address to `0x1C00` plus the code that the device drives during `IntAck`, and loads both `PC` bytes from memory.
1. `inth` fetches the first handler instruction without looking at the request.

`inth` does not disable interrupts and does not save `FR`. With the request still active, the handler is entered again after its first instruction unless that instruction is `intd`. There is no combined return and enable instruction. No document describes a handler protocol, so this is an open decision and not a registered bug.

Three defects affect this path. Both `PC` bytes come from the same address (BUG-012). On the boards the enable state lasts one clock (BUG-013) and no part drives the constant `0x1C` (BUG-014), so `inth` cannot be entered there.

## Differences between Logisim and the boards

| Item                           | Logisim                                  | Boards (tracked netlists)                                                |
| ------------------------------ | ---------------------------------------- | ------------------------------------------------------------------------ |
| Register clocking              | Clock enable, except `ARG`               | Gated clock on every 74574                                               |
| Counters                       | Synchronous load                         | 74193 with asynchronous load, shaped by `PULSE`                          |
| Zero flag                      | 8-input NOR                              | Wrong gate cascade, BUG-001                                              |
| `FR` bits 0 to 4               | Fixed 0, contention when loaded, BUG-015 | Stored when loaded from the bus, cleared by an ALU operation             |
| Bank bit of the control store  | Address bit 15                           | Output enable of the two EEPROMs in each pair                            |
| Interrupt constant `0x1C`      | Constant with bus buffer                 | No driver, BUG-014                                                       |
| Driver and reader select bit 4 | Active high                              | Active low, see [datapath-control.md](datapath-control.md#control-store) |
