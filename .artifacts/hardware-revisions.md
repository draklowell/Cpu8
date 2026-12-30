# Hardware revisions

Investigated on 2026-12-30 at commit `969ca3d`. KiCad 10.0.9 was used on copies. No hardware file was changed.

## Summary

- Verified: the Gerbers, boards and schematics of `61b65db` (2025-11-20, "made order in jlcpcb") agree with each other on all nine boards.
- Verified: no Gerber and no `.kicad_pcb` under `schematics/` changed after `61b65db`. All later fixes exist only in schematics.
- Verified: every difference in F3 of [findings.md](review/findings.md) comes from those later schematic commits. At `61b65db` there were none.
- The boards as delivered therefore contain every F3 difference. The registry tracks them as BUG-002 to BUG-006. Whether each one was reworked by hand is not documented. Logic captures from January 2026 give partial evidence, see below.
- The only evidence that this revision was ordered is the commit message. The repository contains no order confirmation, photograph or rework note.

## Manufactured revision

Evidence per board, identical for `alu_hub`, `backplane`, `core_1`, `core_2`, `core_3`, `interface`, `pc`, `register_file_accum` and `step_counter`:

| Check                                                                              | Result                                                                                                                                 |
| ---------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| Gerbers plotted again from the `61b65db` board compared with the committed Gerbers | All copper, mask, paste, edge and drill files have the same geometry. Seven top silkscreens differ in one text glyph (KiCad 9 and 10). |
| Pad to net map from the Gerber X2 attributes compared with the `61b65db` schematic | Every schematic pin is present with the same net. The remaining pads are marked `N/C`.                                                 |
| `kicad-cli pcb drc --schematic-parity` at `61b65db`                                | 0 parity differences, 0 unconnected items, 0 errors                                                                                    |
| `git diff 61b65db HEAD -- gerbers 'schematics/*.kicad_pcb'`                        | Empty                                                                                                                                  |

The committed Gerbers were plotted on 2025-11-19 between 18:07 and 18:54.

## Changes after manufacturing

Compared by exporting a netlist from every revision. All commits are by Andriy Kryvyi. None changed a board file.

| Commit    | Date       | Message                           | Board       | Electrical change                                                                                                 |
| --------- | ---------- | --------------------------------- | ----------- | ----------------------------------------------------------------------------------------------------------------- |
| `4e932b4` | 2026-01-07 | Push periphery and fix schematics | `alu_hub`   | 12 operand pins of `U4` and `U5` moved between `LOW` and `HIGH` nets                                              |
|           |            |                                   | `core_2`    | Pin 27 of `TABLE7` and `TABLE8` from GND to VCC                                                                   |
|           |            |                                   | `core_3`    | Pin 27 of `TABLE1` to `TABLE6` from GND to VCC                                                                    |
| `3e2a521` | 2026-01-10 | Fix U4 connection in interface    | `interface` | `U4.12` from `/BUS5` to `/BUS6`                                                                                   |
| `10821d8` | 2026-01-10 | Fix inverted pulse                | `core_2`    | Spare NOR gate of `U3` inserted as an inverter after the `U5` NAND that makes `PULSE`                             |
| `67c8b89` | 2026-01-11 | Fix pulse detector                | `core_2`    | `PULSE` made by the `U3` NOR alone. The unused NAND gate gets the reference `U4`, which has no board counterpart. |
| `f0b0a7a` | 2026-01-11 | Add hotfix for timing issue       | `core_1`    | New latch `U5` (74LS573, no footprint) between `/~{InstructionReader}` and `U4.2`, enabled by `/~{Clk}`           |
| `70c3eae` | 2026-01-15 | Remake with ic74373               | `core_1`    | `U5` replaced by 74LS373 with inputs and outputs swapped, see below                                               |
|           |            |                                   | `core_2`    | Unused gate renamed from `U4` back to `U5`. No functional change.                                                 |

`backplane`, `pc`, `register_file_accum` and `step_counter` have no electrical change. `d1c2c1d` changes only simulator pinouts. `e0c78b1` (2025-12-07) changes only Logisim and microcode "to actual physical implementation". `1d6070e` removes `depracated-schematics/`, which holds older designs.

## Differences on the manufactured boards

"To match the current schematic" lists the rework that the current schematic implies. It is not a recommendation.

| Board       | As manufactured                                                                                                                                                                           | To match the current schematic                                                           |
| ----------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------- |
| `alu_hub`   | Low slice `U4` gets A = `HIGH0..3`, B = `LOW4..7`. High slice `U5` gets A = `LOW0..3`, B = `HIGH4..7`. Neither slice receives matching operand nibbles, so two-operand results are wrong. | Reroute `U4` pins 1, 18, 20, 22 and `U5` pins 1, 2, 18 to 23                             |
| `interface` | `U4` outputs B5 and B6 both drive `/BUS5`. Nothing on the board drives `/BUS6` when memory is read.                                                                                       | Separate `U4.12` from `/BUS5` and wire it to `/BUS6`                                     |
| `core_2`    | `PULSE` = NAND(delayed `Clk`, `~CLK`). It rests high, so a selected asynchronous load input on `interface`, `pc` or `step_counter` stays open for most of the step.                       | Separate `U3` pins 11, 12, 13 and `U5` pins 11, 12, 13 from their traces and rewire them |
| `core_2`    | `TABLE7.27` and `TABLE8.27` (`WE#`) at GND                                                                                                                                                | Isolate pin 27 and connect it to VCC                                                     |
| `core_3`    | `TABLE1.27` to `TABLE6.27` (`WE#`) at GND                                                                                                                                                 | Isolate pin 27 and connect it to VCC                                                     |
| `core_1`    | `U4.2` driven directly by `DECODER1.17`. No latch.                                                                                                                                        | Isolate `U4.2` and add an external latch IC                                              |

All ICs sit in DIP sockets according to their footprints, so lifting a pin is possible without cutting a trace. This is an inference from the footprint names.

EEPROM risk: `CE#` is tied to GND on all eight devices and `OE#` is `STATE15` or its inverse. With `WE#` at GND, the bank that is not selected has `CE#` low, `WE#` low and `OE#` high, which is the write condition of a 28C256. The selected bank has `OE#` low, which inhibits writing. In normal operation `STATE15` is high, so `TABLE1`, `TABLE3`, `TABLE5` and `TABLE7` (the interrupt bank) are at risk. Actual corruption is not verified and depends on the device and its software data protection.

## The `core_1` 74LS373

Verified by comparing the symbol instances in `f0b0a7a` and `70c3eae`. The 74LS573 at (208.28, 147.32) was placed with `(mirror y)`. The 74LS373 replaced it at the same position without the mirror. The wires stayed, so the D and Q sides exchanged places.

- The embedded symbol has the standard 74LS373 pinout (D0 = 3, O0 = 2, OE = 1, LE = 11). The swap is in the wiring, not in the symbol.
- Result: O0 meets the output of `DECODER1`, O1 to O7 are tied to GND with outputs enabled, and `U4.2` has no driver.
- Conclusion, high confidence: a drawing error in the current design files. A device wired this way would short outputs and `U4.2` would float. The intended function is that of `f0b0a7a`: decoder to D, Q to `U4.2`.

## Evidence of rework in the captures

`periphery/` holds captures of the real machine from 2026-01-16 to 2026-01-21. The columns are `~CLK`, the internal bus at the backplane header `J2`, the external bus at `PAD2`, and probe wires. All conclusions here are inferences from signal behaviour. The state of the hardware changed between captures.

| Item                | Observation                                                                                                                                                                                                                                                                                               | Conclusion                                                                                                                                                                                         |
| ------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `interface` `U4.12` | Memory bytes with different bits 5 and 6 arrive unchanged on the internal bus: `0x21` and `0x33` on 16 January, `0x33`, `0x40` and `0xB6` on 19 January.                                                                                                                                                  | The defect was corrected on the machine by 16 January. High confidence.                                                                                                                            |
| `core_1` latch      | In many captures of 16 and 19 January `not_instread` falls and rises on the rising `~CLK` edge, half a step after the control word. That is the output of a latch that is open while `~CLK` is high. `test_1/debug_3`, `test_5`, 20 January and 21 January show no such delay.                            | A latch in the direction of `f0b0a7a` was present at times. High confidence. Device type, and whether the probe or the circuit moved later, are unknown.                                           |
| `core_2` `PULSE`    | On 19 January, excluding the disturbed run 12, all 44 address loads near a clock edge follow the rising `~CLK` edge within 6 ms and none follow the falling edge. The other 12 changes clear the address at arbitrary times and look like resets. On 20 January it changes at the start of the same step. | 19 January fits `10821d8` or gating by `~CLK`. It fits neither the manufactured nor the current circuit. 20 January fits the manufactured circuit or a `PULSE` input held high. Medium confidence. |
| `alu_hub` operands  | `test_19_jan/debug_13` runs `inc ac` with `AC` = `0x64` and gets `0x74`. `debug_11` gets `0x70` from `0x60`. The correct results are `0x65` and `0x61`.                                                                                                                                                   | The ALU path did not work in those runs. `inc` alone does not separate missing rework from another fault. Unresolved.                                                                              |
| EEPROM pin 27       | The normal bank executed `nop`, `ldi`, `inc`, `st` and `hlt`. That bank is safe with `WE#` low as well.                                                                                                                                                                                                   | No evidence for or against rework. Unresolved.                                                                                                                                                     |

In run 13 the step counter also skipped steps (2 to 4 and 6 to 8). `st [0x4000]` wrote to `0x4040` as a result. The cause was not investigated.

## Registry entries by revision

State of the [bug registry](../docs/bugs/README.md) on 2026-12-30, `e7ee923`. BUG-008 is fixed in the microcode and in Logisim, but not in ROMs programmed before `db00d5d`. "Manufactured" means the boards without hand modifications.

| Defect group              | Manufactured boards                                       | Current schematics                      | Current layouts |
| ------------------------- | --------------------------------------------------------- | --------------------------------------- | --------------- |
| BUG-002 to BUG-005        | Affected                                                  | Fixed                                   | Affected        |
| BUG-006                   | Affected                                                  | Fixed for the instruction register only | Affected        |
| BUG-001, BUG-013, BUG-014 | Affected                                                  | Affected                                | Affected        |
| BUG-007                   | Not affected                                              | Affected                                | Not affected    |
| BUG-008 to BUG-012        | Only through the programmed ROMs                          | Not affected                            | Not affected    |
| BUG-015, BUG-016          | Not affected, except possibly by old ROM images (BUG-016) | Not affected                            | Not affected    |

## Classification of F1 to F4

(a) present on manufactured boards, (b) only in the current design files, (c) unresolved.

| Item                                         | Class | Explanation                                                                                                                                                |
| -------------------------------------------- | ----- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| F1 `core_1` netlist                          | (b)   | The tracked netlist is `f0b0a7a`, the schematic is `70c3eae`. The manufactured board has neither latch.                                                    |
| F1 `core_2` netlist                          | (b)   | Reference name of one unused NAND gate                                                                                                                     |
| F2                                           | (b)   | Consequence of `70c3eae`. Mapping the 74LS373 name alone would probably not be enough, because the model would then drive GND and `/~{InstructionReader}`. |
| F3 `core_1`, `core_2`, `core_3`, `alu_hub`   | (a)   | Defects of the manufactured revision, corrected later in the schematic only. Rework state is (c) except for the `core_1` latch.                            |
| F3 `interface`                               | (a)   | As above. Corrected on the machine by 16 January.                                                                                                          |
| F4 `core_1` `U5`                             | (b)   | Mirror error in `70c3eae`. ERC at `61b65db` has no such errors.                                                                                            |
| F4 `backplane` power flags                   | (a)   | Identical at `61b65db`. ERC annotation only, both rails come from `J1`.                                                                                    |
| F4 `pin_to_pin` warnings on the other boards | (a)   | Same counts at `61b65db`. Not triaged.                                                                                                                     |
| F4 `core_2` `STATE8` to `STATE10`            | (a)   | Same nets at `61b65db`. They are the flag register outputs with a second label, not a short.                                                               |

Side result for F5, verified on `core_2` at `61b65db` and `HEAD`: the hardware places sign, inverted carry and zero on data bits 5, 6 and 7 (`B_OUT0`, `B_IN0`, `B_IN1`). This matches Logisim.

## Reproduction

Prepare the configuration directory and the corrected library tables as in [kicad.md](tooling/kicad.md#erc-and-drc). Then, with `rev` set to a commit and `work` to a scratch directory:

```bash
mkdir -p "$work/$rev" && git archive "$rev" schematics gerbers | tar -x -C "$work/$rev"
base="$work/$rev/schematics/core_2/core_2"
kicad-cli pcb drc --schematic-parity --format json -o "$work/drc.json" "$base.kicad_pcb"
kicad-cli sch export netlist --format kicadsexpr -o "$work/core_2.$rev.net" "$base.kicad_sch"
kicad-cli pcb export gerbers --board-plot-params --no-protel-ext -o "$work/plot" "$base.kicad_pcb"
kicad-cli pcb export drill --excellon-separate-th -o "$work/plot/" "$base.kicad_pcb"
```

Compare netlists by the set of pins on each net, not by text. Compare Gerbers after resolving aperture numbers and ignoring drawing order. Pad nets can be read directly from a Gerber:

```bash
awk -F'[,*]' '/^%TO.P/{p=$2"."$3} /^%TO.N/{n=$2} /D03\*/&&p{print p,n;p=""}' \
    gerbers/core_3/core_3-F_Cu.gbr | grep '\.27 '
```

For the captures, take the last samples of each `clk` phase, match debug and interface phases from the first rising edge as [join.py](../periphery/join.py) does, and compare the time of each address or `not_instread` change with the previous `clk` edge. Step is `(state >> 3) & 15`.

## Open questions for the maintainers

1. Were the Gerbers of `61b65db` uploaded unchanged, and was there any later order or second revision?
1. Which reworks are on the machine now, per board? In particular the 12 ALU operand pins and pin 27 of the eight EEPROMs.
1. Which `PULSE` circuit is fitted, and why did its behaviour change between 19 and 20 January 2026?
1. Is the fitted latch a 74LS373 or a 74LS573, and how is it wired?
1. What was changed before `interface_after_fix.csv` on 19 January, and did a complete program ever run correctly?
1. Should the board files be updated for a new revision, or are the schematics meant to document the reworked machine?

## Not checked

Copper connectivity was checked through DRC and geometry, not by tracing Gerber polygons. Timing, contention across boards, untriaged ERC warnings and the older boards in `depracated-schematics/` were not reviewed.
