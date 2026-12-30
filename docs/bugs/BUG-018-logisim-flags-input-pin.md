# BUG-018: Logisim flags input pin drives against the bus

| Field          | Value                                                       |
| -------------- | ----------------------------------------------------------- |
| Status         | Open                                                        |
| Severity       | Medium                                                      |
| Modules        | Logisim circuit `FlagRegister`                              |
| Parts and nets | Input pin `FlagsIn` at (230,470), input buffer at (300,570) |
| Reported       | 2026-12-30, found with the verification suite               |
| Related        | [BUG-015](BUG-015-logisim-flag-register-contention.md)      |

## Affected components

| Component  | State        | Affected from          | Affected until |
| ---------- | ------------ | ---------------------- | -------------- |
| Logisim    | Affected     | `0c79832` (2025-09-18) |                |
| Schematics | Not affected |                        |                |
| PCB        | Not affected |                        |                |

The pin has no three-state attribute in any revision since `0c79832`. Only the present model was simulated. The boards select the register input with separate bus buffers on core_2.

## Description

The ALU releases its flag outputs while it is not selected. `FlagsIn` is not marked as a three-state pin. Logisim-evolution 3.8.0 and 3.9.0 then replace the floating level by a defined one. The pin drives bits 5 to 7 of the register input while the bus buffer drives them as well.

Logisim-evolution 4.0.0 passes the floating level on, so the same model works there. `main.circ` was saved with 3.9.0dev.

This is a separate fault from BUG-015, which concerns the constant on bits 0 to 4 and exists in all three versions.

## Impact

- This affects loads of `fr` from the bus with any of bits 5 to 7 set, in Logisim 3.8.0 and 3.9.0.
- The register stores error values in the flag bits. They reach the address of the control store. The CPU then makes no further writes and does not halt.
- Loads with bits 5 to 7 clear and flags set by the ALU are correct.

## Fix

### Logisim

Not fixed. Proposal: set the "Three-state?" attribute of `FlagsIn` to yes.

### Schematics

Not required.

### PCB

Not required.

### Physical board rework

Not required.

## Workaround

Use Logisim-evolution 4.0.0.

## Verification

- `ldi fr` with 0x20, 0x80 and 0xE0, followed by `st` and `hlt`, was run in the complete `CPU` circuit. In 3.8.0 and 3.9.0 the program does not reach `hlt`. In 4.0.0 it stores the loaded value.
- In a scratch copy with the proposed attribute, 3.9.0 stores the correct value in all cases.
- Loading 0x01 gives error bits in all of these runs, which is BUG-015.
