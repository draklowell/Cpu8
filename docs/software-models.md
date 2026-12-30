# Faults of the emulator and the netlist simulator

Verified on 2026-12-30 at commit `969ca3d`. These faults exist only in software models, so they are not in the [bug registry](bugs/README.md). They decide which test results can be used as evidence about the CPU. None of the faults below is fixed at `08287ae`.

## Which model to trust

| Question                                                                   | Usable model                        | Not usable                  |
| -------------------------------------------------------------------------- | ----------------------------------- | --------------------------- |
| Instruction semantics, cycles                                              | Logisim, except BUG-015 and BUG-016 | Emulator                    |
| Zero flag, register clocks, interrupt enable on the boards                 | Netlist simulator                   | Logisim, emulator           |
| Subtraction, `cmp`, `dec`, `sbb`, `dcb` and carry after logic instructions | Logisim                             | Netlist simulator, emulator |
| Timing on real boards                                                      | None                                | All                         |

The netlist simulator uses tracked netlists. They include the later schematic fixes, so it does not represent the manufactured boards. The tracked `core_1` netlist also predates `70c3eae` and does not contain BUG-007.

## Emulator

Found by comparison with the instruction model in [isa.md](architecture/isa.md). All faults are in [emulator.cpp](../emulator/src/emulator.cpp).

### Instruction semantics

| Function                  | Behaviour                                                                                         |
| ------------------------- | ------------------------------------------------------------------------------------------------- |
| `popWord`                 | Exchanges the two bytes and adds 4 to `SP`. `ret`, `pop x`, `pop y` and `pop z` are wrong.        |
| `pushByte`, `popByte`     | Decrement before write and read before increment. The microcode does the opposite.                |
| `op_ldx`                  | Stores the low byte of the address instead of the memory value                                    |
| Handler of `0x70` `jcx`   | Tests `Z` instead of `C`                                                                          |
| Handlers `0xD5` to `0xD9` | `cmp xh` compares `AC`, and each following opcode uses the previous register. `ZH` is never used. |
| `op_shl`, `op_shr`        | Change flags                                                                                      |
| `op_inth`                 | Not implemented. Interrupt requests do not exist.                                                 |
| `op_nand`, `op_xor`       | Always clear `C`. The 74181 in Logisim does not. Intent unknown.                                  |

`SP` starts at `0xFFFF` and interrupts start disabled. Logisim starts with `SP` = 0 and interrupts enabled.

The emulator shared BUG-009 with the microcode until `4e8bee4` fixed both. It never had BUG-008, BUG-010 or BUG-011.

### Flag register layout

Logisim (`FlagRegister` splitters) and the boards (`core_2` `B_IN0`, `B_IN1`, `B_OUT0`, `U2`) use bit 5 for sign, bit 6 for inverted carry and bit 7 for zero. The Gerbers of `61b65db` show the same nets. The emulator uses bit 2 for sign, bit 1 for inverted carry and bit 0 for zero ([emulator.cpp](../emulator/src/emulator.cpp), `CPU::setFlags`). It is the only model with this order. Conditional instructions work inside each model, but moving, pushing, storing or loading `FR` gives different data. Conclusion: emulator defect. The documentation never states bit positions.

### Cycle counts

The emulator returns 5 cycles for binary and 7 for immediate ALU instructions. Microcode takes 6 and 8, confirmed in Logisim and the netlist simulator. Commit `e0c78b1` (2025-12-07) added the step that copies `AC` to `ARG` high, which is exactly the missing cycle. The emulator table was not updated. Its code also returns 5 for `sbbi` and 2 instead of 3 for conditional returns and `x` variants that are not taken. Conclusion: emulator defect caused by an old microcode version.

## Netlist simulator

### 74181 carry

[ic74181.py](../simulator/simulator/engine/entities/ics/ic74181.py) reports a carry when the intermediate result is negative. A 74181 computes A plus not B, so `Cn+4` is active when there is no borrow. The high nibble of `sub`, `dec`, `sbb`, `dcb` and the flags of `cmp` are therefore wrong in the simulator, for example `0x17 - 0x17 = 0xF0`. Logisim agrees with an independent gate-level model for 256 vectors. In logic mode the simulator always reports no carry, while Logisim and the gate-level model compute it. Existing tests do not detect either.

BUG-001 was first reported with a `cmpi` example that combined BUG-001, BUG-008 and this fault.

### Interrupts

The interface component holds the request input low and does not supply an interrupt code. Interrupt entry cannot be tested without changing it.
