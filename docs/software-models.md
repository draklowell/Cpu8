# Emulator and netlist simulator

The models differ in which aspects of the CPU they represent. The [emulator bug registry](bugs/README.md#emulator) records known faults and their fix status.

## Which model to use

| Question                                                                                                                                                                                                                  | Model                        |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------- |
| Instruction results and nominal cycle ranges                                                                                                                                                                              | Logisim and the C++ emulator |
| Individual microinstructions and interrupt acknowledge timing                                                                                                                                                             | Logisim                      |
| Zero flag, register clocks and interrupt enable on the boards                                                                                                                                                             | Netlist simulator            |
| Timing on real boards                                                                                                                                                                                                     | Physical measurements        |
| The netlist simulator uses tracked netlists. They include the later schematic fixes, so it does not represent the manufactured boards. The tracked `core_1` netlist also predates `70c3eae` and does not contain BUG-007. |                              |

## Emulator

The C++ API reports file, instruction table and program errors through `emu::Error`. Callers can inspect the error category and optional file and line through `kind()` and `location()`. `what()` and stream output include the same diagnostic text.

The emulator follows the implemented [ISA](architecture/isa.md) for word stack order, flag positions, branches, indexed loads and ALU behavior. Tests compare the cycle range of every defined opcode with the generated microcode table. The emulator operates at instruction boundaries and counts nominal instruction cycles.

`CPU::requestInterrupt(code)` queues one request. A newer request replaces a pending code. An enabled CPU services it before executing another instruction, saves the next instruction address and jumps through the vector at `0x1C00 + code`. The first handler instruction runs before another interrupt can be accepted, matching the fetch at the end of `inth`. Direct execution of `inth` uses code zero. Reset clears the pending request and starts with interrupts enabled and `SP=0`.

The emulator shared BUG-009 with the microcode until `4e8bee4` fixed both. The Logisim behavior used for logic carry and reset remains a reference for the model while the corresponding ISA decisions are open.

## Netlist simulator

### 74181 carry

[ic74181.py](../simulator/simulator/engine/entities/ics/ic74181.py) reports a carry when the intermediate result is negative. A 74181 computes A plus not B, so `Cn+4` is active when there is no borrow. The high nibble of `sub`, `dec`, `sbb`, `dcb` and the flags of `cmp` are therefore wrong in the simulator, for example `0x17 - 0x17 = 0xF0`. Logisim agrees with an independent gate-level model for 256 vectors. In logic mode the simulator always reports no carry, while Logisim and the gate-level model compute it. Existing tests do not detect either.

BUG-001 was first reported with a `cmpi` example that combined BUG-001, BUG-008 and this fault.

### Interrupts

The interface component holds the request input low and does not supply an interrupt code. Interrupt entry cannot be tested without changing it.
