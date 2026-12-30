# BUG-009: Untaken jumps and calls execute their operand

| Field          | Value                                                              |
| -------------- | ------------------------------------------------------------------ |
| Status         | Fixed                                                              |
| Severity       | High                                                               |
| Modules        | Microcode                                                          |
| Parts and nets | Conditional `j*-[word]` and `c*-[word]` in `microcode/generate.py` |
| Reported       | 2026-12-30, found while verifying BUG-001                          |
| Related        | [BUG-001](BUG-001-zero-flag-detection.md)                          |

## Affected components

| Component  | State        | Affected from                    | Affected until         |
| ---------- | ------------ | -------------------------------- | ---------------------- |
| Logisim    | Fixed        | `84c7ac7` (2025-09-29)           | `4e8bee4` (2026-12-30) |
| Schematics | Not affected |                                  |                        |
| PCB        | Not affected |                                  |                        |
| Microcode  | Fixed        | `84c7ac7` (2025-09-29)           | `4e8bee4` (2026-12-30) |
| Emulator   | Fixed        | Not traced, present at `969ca3d` | `4e8bee4` (2026-12-30) |

Logisim was affected through its embedded ROM contents. `84c7ac7` is the earliest revision that was checked. The boards are affected only through the programmed ROMs. ROMs programmed from microcode before `4e8bee4` still contain the bug.

The microcode and emulator behaved the same way. The behavior was treated as a bug and corrected in both.

## Description

Conditional jumps and calls are followed by a two-byte address. When the condition was false, the microcode started the next instruction fetch without advancing the program counter past that address. The CPU then executed the two address bytes as instructions.

## Impact

With the old microcode:

- This affects the 12 conditional instructions `jnz`, `jz`, `jnc`, `jc`, `jp`, `jm`, `cnz`, `cz`, `cnc`, `cc`, `cp` and `cm` with a word operand. The opcodes are the odd values from 0x69 to 0x73 and 0x77 to 0x7C.
- The effect depends on the target address. An address byte of 0x00 executes `nop`. Other values can change registers, write to memory or consume the following bytes as operands.
- `jmp`, `call`, the `x` variants and conditional returns are not affected.

## Fix

### Logisim

Fixed in `4e8bee4`. The four ROMs of `InstructionDecoder` in `logisim/main.circ` were patched at 480 addresses. These are steps 0 to 4 of the 12 instructions in the 8 flag and interrupt contexts where the condition is false.

| ROM location | Image      | Changed words |
| ------------ | ---------- | ------------- |
| (510,360)    | `rom0.bin` | 384           |
| (520,600)    | `rom1.bin` | 480           |
| (520,840)    | `rom2.bin` | 288           |
| (530,1080)   | `rom3.bin` | 192           |

The new words use the encoding of the microcode at `e0c78b1`, which the rest of these ROMs follows. Do not load a complete image from the current generator without the conversion in [datapath-control.md](../architecture/datapath-control.md#control-store). `logisim/dragonfly.circ` contains no microcode.

### Schematics

Not required.

### PCB

Not required.

### Microcode

Fixed in `4e8bee4`. The untaken path of the `[word]` jump and call generators increments the program counter in two steps before `NextOperation`. It takes 5 cycles instead of 3. Taken paths, `jmp`, `call`, the `x` variants and conditional returns are unchanged.

### Emulator

Fixed in `4e8bee4`. The untaken branches of `op_jmp_cond` and `op_call_cond` advance `PC` by 2 and report 5 cycles.

### Physical board rework

Not recorded. Run `make microcode` and reprogram the ROMs that hold `rom0.bin`, `rom1.bin` and `rom2.bin`, which are also written as the halves `table0.bin` to `table5.bin`. `rom3.bin` did not change. No wiring changes are needed.

## Workaround

With the old ROM contents, place the target at an address whose two bytes are harmless opcodes. For example, 0x0000 executes two `nop` instructions.

## Verification

- Before the fix, the simulator ran `jz` with operand 0x0020 and Z = 0. It executed 0x00 as `nop` and then 0x20 as `st-[word]-zl`, which caused an invalid memory write.
- The program counter counts once per clock while `PCINC` is high, because its count input is the NAND of `PCINC` and `~{CLK}`. `ReadWord` already relied on consecutive increments.
- The generated ROMs were compared before and after the fix. Only the 480 addresses listed above differ. The Logisim ROMs changed at the same addresses, and the change equals the one produced by applying the fix to the generator at `e0c78b1`.
- `tests/test_branch_microcode.py` checks the generated control words and runs all 12 untaken instructions in the simulator with an operand that halts the CPU if it is executed. It fails without the fix.
- Logisim-evolution 3.9.0 ran each of the 12 instructions with a false condition. The unpatched model never reached the instruction after the operand. The patched model did. The reset and wait switches were replaced with constants in a temporary copy.
- The emulator was built and ran all 12 instructions. Untaken instructions continue after the operand, and taken instructions behave as before.
- Logisim 4.0.0 ran all 222 opcodes on the patched `main.circ` with two random states per opcode. Every clock matched a model of the current microcode. The known contention of BUG-015 was excluded.
- In `asm_toolchain/examples_asm/mul/mul.s` ordinary code follows such jumps, which supports the reading as a bug. In the microcode model, 15 times 2 returns 0x001E.
- No board was tested.
