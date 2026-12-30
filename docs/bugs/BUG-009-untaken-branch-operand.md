# BUG-009: Untaken jumps and calls execute their operand

| Field          | Value                                                              |
| -------------- | ------------------------------------------------------------------ |
| Status         | Open                                                               |
| Severity       | High                                                               |
| Modules        | Microcode                                                          |
| Parts and nets | Conditional `j*-[word]` and `c*-[word]` in `microcode/generate.py` |
| Reported       | 2026-12-30, found while verifying BUG-001                          |
| Related        | [BUG-001](BUG-001-zero-flag-detection.md)                          |

## Affected components

| Component  | State        | Affected from                    | Affected until |
| ---------- | ------------ | -------------------------------- | -------------- |
| Logisim    | Affected     | `84c7ac7` (2025-09-29)           |                |
| Schematics | Not affected |                                  |                |
| PCB        | Not affected |                                  |                |
| Microcode  | Affected     | `84c7ac7` (2025-09-29)           |                |
| Emulator   | Affected     | Not traced, present at `969ca3d` |                |

Logisim is affected through its embedded ROM contents. `84c7ac7` is the earliest revision that was checked. The boards are affected only through the programmed ROMs.

The microcode and emulator behave the same way. The authors have not confirmed whether this was intended.

## Description

Conditional jumps and calls are followed by a two-byte address. When the condition is false, the microcode starts the next instruction fetch without advancing the program counter past that address. The CPU then executes the two address bytes as instructions.

## Impact

- This affects the 12 conditional instructions `jnz`, `jz`, `jnc`, `jc`, `jp`, `jm`, `cnz`, `cz`, `cnc`, `cc`, `cp` and `cm` with a word operand.
- The effect depends on the target address. An address byte of 0x00 executes `nop`. Other values can change registers, write to memory or consume the following bytes as operands.
- `jmp`, `call`, the `x` variants and conditional returns are not affected.

## Fix

### Logisim

Not fixed. Load the ROM contents generated from the corrected microcode.

### Schematics

Not required.

### PCB

Not required.

### Microcode

Not fixed. Proposal: in the untaken branch of the `[word]` jump and call generators, emit two `code(program_counter_increment=1)` steps before `NextOperation`. Then run `make microcode` and reprogram the ROMs.

### Emulator

Not fixed. Proposal: advance `PC` by 2 in the untaken branches of `op_jmp_cond` and `op_call_cond`.

### Physical board rework

Not recorded. Only the microcode ROMs need reprogramming.

## Workaround

Place the target at an address whose two bytes are harmless opcodes. For example, 0x0000 executes two `nop` instructions.

## Verification

- The simulator ran `jz` with operand 0x0020 and Z = 0. It executed 0x00 as `nop` and then 0x20 as `st-[word]-zl`, which caused an invalid memory write.
- The emulator source at `969ca3d` returns from the untaken branch without reading the operand.
- The proposed fix was not tested.
