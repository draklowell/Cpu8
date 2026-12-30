# BUG-019: Logisim reset does not enable interrupts

| Field          | Value                                            |
| -------------- | ------------------------------------------------ |
| Status         | Open                                             |
| Severity       | Medium                                           |
| Modules        | Logisim circuit `InstructionDecoder`             |
| Parts and nets | J-K flip-flop at (480,170)                       |
| Reported       | 2026-12-30, found with the verification suite    |
| Related        | [BUG-013](BUG-013-interrupt-enable-flip-flop.md) |

## Affected components

| Component  | State        | Affected from          | Affected until |
| ---------- | ------------ | ---------------------- | -------------- |
| Logisim    | Affected     | `84c7ac7` (2025-09-29) |                |
| Schematics | Not affected |                        |                |
| PCB        | Not affected |                        |                |

On the boards, reset clears the flip-flop U3 on core_1. `84c7ac7` added the flip-flop to the model. The circuit has had no reset input in any revision since then.

## Description

The flip-flop stores "interrupts disabled". It starts at 0 when the simulation starts, so interrupts are enabled. `InstructionDecoder` has no `NotReset` pin, so a CPU reset leaves the flip-flop unchanged.

## Impact

- If `intd` was executed before a CPU reset, interrupts stay disabled after the reset. On the boards, reset enables them.
- The state after reset therefore depends on the previous program. The first run after starting the simulation is not affected.

## Fix

### Logisim

Not fixed. Proposal: add a `NotReset` input to `InstructionDecoder` and connect it, inverted, to the asynchronous clear input of the flip-flop.

### Schematics

Not required.

### PCB

Not required.

### Physical board rework

Not required.

## Workaround

Execute `inte` or `intd` at the start of a program, or reset the simulation instead of the CPU.

## Verification

- In the complete `CPU` circuit, `intd` was executed, `NotReset` was held low for two clocks, and `Irq` was then raised for 12 clocks. `IntAck` stayed 0. With `nop` or `inte` instead of `intd`, the request was acknowledged. The result is the same in Logisim-evolution 3.8.0, 3.9.0 and 4.0.0.
- That interrupts should be enabled after reset is taken from the reset circuit of the boards. No other document states the intent.
