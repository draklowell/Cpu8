# BUG-040: Linker guide omits the reset address constraint

| Field          | Value                                                                                                                                |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| Status         | Fixed                                                                                                                                |
| Severity       | Medium                                                                                                                               |
| Modules        | Linker documentation                                                                                                                 |
| Parts and nets | [Assembly guide](../../asm_toolchain/docs/ASM_DOCUMENTATION.md), `--entry` and [Linker.cpp](../../asm_toolchain/src/link/Linker.cpp) |
| Reported       | 2027-01-01, `adfa052`                                                                                                                |
| Related        | None                                                                                                                                 |

## Affected components

| Component            | State        | Affected from                     | Affected until         |
| -------------------- | ------------ | --------------------------------- | ---------------------- |
| Logisim              | Not affected |                                   |                        |
| Schematics           | Not affected |                                   |                        |
| PCB                  | Not affected |                                   |                        |
| Microcode            | Not affected |                                   |                        |
| Linker documentation | Fixed        | Present at `9c87bbc` (2025-10-27) | `191da17` (2027-01-01) |

The fault concerns the documented linker behavior. Logisim, the schematics, the PCB and the microcode do not read linker options.

## Description

The guide described `--entry` as selecting the entry point without explaining the reset path. The linker validates that the symbol exists and lies in ROM. It preserves object order and emits a flat image without entry metadata. The [CPU starts at address zero](../architecture/cpu.md#reset).

## Impact before the fix

A valid link can start in a subroutine before startup code initializes the stack. A nonzero entry can also be intentional when a reset stub transfers control to it.

## Fix

### Linker documentation

The guide and `cpul --help` explain the global symbol check, the CPU reset address and input order. Existing layouts with a reset stub are preserved.

### Logisim, schematics and PCB

No changes required.

### Physical board rework

Not recorded.

## Workaround for earlier versions

Put startup code first or supply an explicit jump at zero. Check the symbol addresses with `--map` and inspect the first instruction.

## Verification

The regression test checks help output and links a reset jump before a separate entry object. The image begins with `75 00 03 DD`.

### Before the fix

Reproduced with builds of `9c87bbc` and `adfa052`. `9c87bbc` is the earliest revision tested for this report. The introducing commit was not traced.

Assemble [sum.s](../../asm_toolchain/examples_asm/sum.s) and [main.s](../../asm_toolchain/examples_asm/main.s) separately with `cpua --object`. Link the sum object first with `cpul` and `--entry main --map build/sum.map`. The map places `sum` at `0x0000` and `main` at `0x0002`. The image starts with `8A 84` (`add zh`, `ret`). Reversing the order at `adfa052` put `main` at zero.
