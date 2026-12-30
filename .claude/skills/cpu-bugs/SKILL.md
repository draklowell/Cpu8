---
name: cpu-bugs
description: Record, update and look up CPU hardware and microcode bugs in the docs/bugs/ registry of this repository. Use this skill whenever a defect in the Logisim model, KiCad schematics, PCB layouts, fabricated boards or microcode is found, suspected, fixed or reworked, even if the user only says "this chip is wired wrong", "jz always jumps", "why does the board do X" or "I fixed the ALU". Also use it before debugging CPU misbehaviour, before editing schematics or layouts, and before ordering boards, to check which bugs are already known.
---

# CPU bug registry

Every CPU bug has one Markdown file in `docs/bugs/` and one row in `docs/bugs/README.md`. The same bug can be fixed in the schematics and still be present on the real boards, so each report tracks every component separately. Write all reports in English.

## Workflow

1. Read `docs/bugs/README.md` and search `docs/bugs/` for the module, chip, net and symptom. If the bug is already there, update that file. Two symptoms with one root cause are one bug. Two root causes behind one symptom are two bugs that link to each other.
2. Establish the facts from the design files as described below. Treat commit messages, earlier reports and the user's diagnosis as leads, because they have been wrong before.
3. For a new bug, copy `assets/bug-template.md` to `docs/bugs/BUG-NNN-short-slug.md`, using the next free number. Never reuse or renumber identifiers.
4. Update the row in `docs/bugs/README.md` in the same change.
5. Run `make markdown-check`.

Recording a bug does not include fixing it. Change the design only when asked.

## Components

| Component | Source of truth |
| --- | --- |
| Logisim | `logisim/main.circ`, including the microcode embedded in its ROM components |
| Schematics | `schematics/**/*.kicad_sch` |
| PCB | `schematics/**/*.kicad_pcb` and `gerbers/` |
| Microcode | `microcode/`, listed only when relevant |
| Emulator | `emulator/`, listed only when relevant |

The first three always get a row, even when they are not affected. State why a component is not affected, for example that Logisim has no equivalent of a write enable pin.

The fabricated boards were ordered from the gerbers in commit `61b65db` (2025-11-20). A later schematic fix does not change them. The PCB is fixed only when a layout contains the fix. Record hand modifications of a real board under "Physical board rework", because they do not change the layout. If nobody confirmed a rework, write "Not recorded".

## Affected range

- **Affected from** is the first commit that contains the bug. Files moved during the project, so also check `schematics/gen2/` and the older module directories.
- **Affected until** is the first commit that contains the complete fix, with its date. The bug is present up to, but not including, that commit. Leave the cell empty while the component is still affected.
- A partial fix does not end the range. Describe it in the Fix section.
- If the origin was not traced, name the earliest commit that was checked and say so.

A bug is `Open` while at least one component is affected and `Fixed` when none is.

## Establishing facts

Compare pin connectivity, not only text diffs. KiCad files contain many cosmetic changes.

```bash
git log --all --format='%h %ad %an %s' --date=short -- '*interface.kicad_sch'
git log --all --format='%h %ad %s' --date=short -- '*interface.kicad_pcb'
uv run dragonfly inspect pin interface U4 12
git show 61b65db:gerbers/interface/interface-F_Cu.gbr | grep -A1 'TO.P,U4,12,'
```

- Gerber copper files name the component, pin and net of every pad. They are the most direct evidence for the real boards. The directories `pc`, `stack`, `alu` and `register_accum` hold the program counter, stack pointer, ALU hub and register file.
- A `.kicad_pcb` file stores the net name of each pad, so it can be read at any commit with `git show`.
- `dragonfly inspect` and the simulator read `simulator/netlists/*.frp`. These exports can be older than the schematic. Compare the last commits of both files before relying on them.
- Check pin numbers against the datasheet pinout. Chips with the same function can differ, such as 74LS573 and 74LS373.
- For logic faults, evaluate the full truth table where practical and state how many cases fail.
- The simulator and emulator can have faults of their own. Confirm an unexpected result against the datasheet or netlist.

Separate what was verified from what was inferred. Write "Unknown" instead of guessing.

## Writing the report

Someone holding a soldering iron should be able to act on the report without opening KiCad.

- Name the module, reference, pin number, pin function and net, for example "interface U4 pin 12 (B6) is on `BUS5` instead of `BUS6`".
- In Impact, list what breaks: instructions, bits, buses, and whether the failure is constant or intermittent. Mention possible electrical damage.
- In Fix, write one subsection per component. For a completed fix, list every rewired pin with its old and new net, and every added, removed or replaced part. For an open bug, give a proposal and label it as not implemented.
- Follow the writing rules in `AGENTS.md`.
