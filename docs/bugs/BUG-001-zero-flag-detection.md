# BUG-001: Zero flag detection uses the wrong gate function

| Field          | Value                                                                                                                          |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| Status         | Open                                                                                                                           |
| Severity       | High                                                                                                                           |
| Modules        | alu_hub                                                                                                                        |
| Parts and nets | U9 and U10 (74LS02), `ALUZO` on BC1 pin A60, `STATE10` on core_2                                                               |
| Reported       | 2026-01-14, `31d933b`                                                                                                          |
| Related        | [BUG-003](BUG-003-alu-operand-nibbles.md), [BUG-008](BUG-008-cmp-carry-input.md), [BUG-009](BUG-009-untaken-branch-operand.md) |

## Affected components

| Component  | State        | Affected from          | Affected until |
| ---------- | ------------ | ---------------------- | -------------- |
| Logisim    | Not affected |                        |                |
| Schematics | Affected     | `c406019` (2025-10-23) |                |
| PCB        | Affected     | `0908338` (2025-11-02) |                |

Logisim uses one 8-input NOR gate, which is correct. This was checked in every revision of the current CPU model since `0c79832`. The schematic error appeared when the ALU was moved to KiCad in `schematics/alu` and was copied into the current `alu_hub`.

## Description

`ALUZO` must be 1 only when all eight ALU outputs are 0. The circuit builds it from 2-input NOR gates:

| Stage | Gates                             | Function                             |
| ----- | --------------------------------- | ------------------------------------ |
| 1     | U10 pins 1 and 4, U9 pins 1 and 4 | NOR of F0/F1, F2/F3, F4/F5 and F6/F7 |
| 2     | U10 pin 10, U9 pin 10             | NOR of two stage 1 outputs           |
| 3     | U9 pin 13                         | NOR of the two stage 2 outputs       |
| 4     | U10 pin 13                        | Inverter that drives `ALUZO`         |

Stage 2 needs AND. With NOR the result is:

```text
ALUZO = ((F0 | F1) & (F2 | F3)) | ((F4 | F5) & (F6 | F7))
```

The full truth table gives a wrong value for 208 of 256 results. A result of 0x00 gives 0 instead of 1. Another 207 results give 1 instead of 0. The remaining 48 non-zero results, such as 0x01, are correct.

## Impact

- `STATE10` is wrong after most ALU operations that update the flags. A zero result never sets Z.
- `jz`, `jzx`, `cz` and `rz` are not taken after a zero result and are taken after most non-zero results.
- `jnz`, `jnzx`, `cnz` and `rnz` fail in the opposite way.
- The stored flags are also wrong when `fr` is read or pushed.
- Sign and carry use separate signals and are not affected.

The failure depends only on the ALU result, so it is constant for a given result.

On a board without the BUG-003 rework, the ALU result itself can also be wrong. Consider both bugs when comparing measurements with this report.

## Fix

### Logisim

Not required.

### Schematics

Not fixed. Proposal: replace stages 2 to 4 with one 4-input AND gate, for example half of a 74LS21.

| 74LS21 pin | Connection       |
| ---------- | ---------------- |
| 1, 2       | U10 pins 1 and 4 |
| 4, 5       | U9 pins 1 and 4  |
| 6          | `ALUZO`          |
| 7, 14      | GND, VCC         |

Disconnect U10 pin 13 from `ALUZO`.

### PCB

Not fixed. The layout needs the same change.

### Physical board rework

Not recorded. Untested proposal: bend U10 pin 13 out of its socket and add a 74LS21 wired as in the table above. The `Zero1` test point is on `ALUZO`.

## Workaround

None in microcode, because `ALUZO` does not distinguish zero from 48 non-zero results. Programs can use sign or carry conditions instead.

## Verification

- Gate connections were read from the schematic and layout at `61b65db` and the schematic at `969ca3d`. All 256 results were evaluated.
- The formula above, together with BUG-006 and the known subtraction fault of the simulator, predicts the flags of all 86 ALU opcodes in the simulator exactly.
- The Logisim zero flag matched a model of the microcode for all 222 opcodes.
- The simulator at `969ca3d` confirms the effect. After 5 XOR 5 the ALU output is 0x00 and Z is 0. After 5 XOR 0 the output is 0x05, Z is 1 and `jz` is taken.
- The original report stated that `ALUZO` is always 0. That is incorrect. Its test used `cmpi`, which also has BUG-008.
- The fault was not measured on a real board.
