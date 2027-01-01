# BUG-010: Byte pop moves the stack pointer by two

| Field          | Value                                                                      |
| -------------- | -------------------------------------------------------------------------- |
| Status         | Fixed                                                                      |
| Severity       | High                                                                       |
| Modules        | Microcode                                                                  |
| Parts and nets | `Pop` in `microcode/generate.py`, stack pointer increment (image 2, bit 7) |
| Reported       | 2026-12-30, found while comparing the microcode with Logisim               |
| Related        | None                                                                       |

## Affected components

| Component  | State        | Affected from          | Affected until         |
| ---------- | ------------ | ---------------------- | ---------------------- |
| Logisim    | Fixed        | `2f3b4f7` (2025-10-05) | `ba3d454` (2026-12-30) |
| Schematics | Not affected |                        |                        |
| PCB        | Not affected |                        |                        |
| Microcode  | Fixed        | `2f3b4f7` (2025-10-05) | `ba3d454` (2026-12-30) |

Logisim was affected through its embedded ROM contents. They matched the microcode generated at `2f3b4f7` and `e0c78b1`. The boards are affected only through the programmed ROMs. ROMs programmed from microcode before `ba3d454` still contain the bug. The emulator moves `SP` by one for a byte `pop`.

The microcode of `84c7ac7` incremented `SP` once per byte. The error appeared when `2f3b4f7` rebuilt the stack routines for a single bus.

## Description

`SP` points to the next free byte. A byte `push` writes at `SP` and decrements it once. A byte `pop` must therefore increment `SP` once and read.

Before the fix, the `Pop` routine had these four steps:

| Step | Action                                    |
| ---- | ----------------------------------------- |
| 1    | `SP` + 1                                  |
| 2, 3 | Address register from `SP`                |
| 4    | Target from memory, `SP` + 1, address + 1 |

The increments in step 4 were needed by `PopWord`, which called `Pop` for the high byte and then read the low byte. A byte `pop` stopped after step 4, so `SP` ended one too high.

## Impact

With the old microcode:

- This affects `pop-ac`, `pop-xh`, `pop-yl`, `pop-yh`, `pop-fr`, `pop-zl` and `pop-zh` (opcodes 0x5F to 0x65). The popped value is correct.
- After one `push` and `pop` pair, `SP` is one higher than before. Every further pair adds one.
- The next `pop` or `ret` reads from the wrong address. A subroutine that saves a register with `push` and `pop` returns to a wrong address.
- `pop-x`, `pop-y`, `pop-z` and all returns are correct. The failure is constant.

## Fix

### Logisim

Fixed in `ba3d454`. Two ROMs of `InstructionDecoder` in `logisim/main.circ` were patched at 112 addresses. These are step 3 of the seven instructions in all 16 flag and interrupt contexts, counted from 0.

| ROM location | Image      | Bit | Signal                  | Old | New |
| ------------ | ---------- | --- | ----------------------- | --- | --- |
| (520,840)    | `rom2.bin` | 7   | Stack pointer increment | 1   | 0   |
| (530,1080)   | `rom3.bin` | 3   | Address increment       | 1   | 0   |

All other words are unchanged.

### Schematics

Not required.

### PCB

Not required.

### Microcode

Fixed in `ba3d454`. The last step of `Pop` no longer increments `SP` and the address register. `PopWord` has its own read step for the high byte, which keeps both increments. The generated images differ from the previous ones only at the 112 addresses above. A byte `pop` still takes 7 cycles, and a word `pop` takes 8.

### Physical board rework

Not recorded. Run `make microcode` and reprogram the ROMs that hold `rom2.bin` and `rom3.bin`, which are also written as the halves `table4.bin` to `table7.bin`. `rom0.bin` and `rom1.bin` did not change. No wiring changes are needed.

## Workaround

With the old ROM contents, push and pop register pairs only, for example `push-x` and `pop-x`. Alternatively, execute two byte pushes for every byte `pop`.

## Verification

- Before the fix, Logisim circuit `CPU` was compared with a model of the microcode in every clock for all 222 opcodes. Both added two to `SP`. The netlist simulator gave the same result.
- Program `14 FF FE 54 5F DD` (`ldi-sp 0xFFFE`, `push-ac`, `pop-ac`, `hlt`) ended with `SP` = 0xFFFF before the fix. It ends with 0xFFFE after the fix in Logisim 4.0.0. Three such pairs in a row also end with 0xFFFE.
- After the fix, all 222 opcodes matched the model of the new microcode in Logisim in every clock, with two random states per opcode. The known contention of BUG-015 was excluded.
- A subroutine with `push-ac`, `pop-xh` and `ret` returns to its caller and restores `SP` in Logisim and in the netlist simulator.
- `tests/test_pop_microcode.py` checks the increments of all byte and word pops and runs this subroutine in the simulator. It fails without the fix.
- No board was tested.
- No document states the intended behaviour. The symmetry with `push`, the older microcode and the emulator support the expected value.
