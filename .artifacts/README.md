# Project knowledge base

Persistent notes for coding agents and reviewers. Source files remain authoritative. CPU defects are recorded in the [bug registry](../docs/bugs/README.md), not here. These documents hold the context: architecture, tooling, test methods, evidence and open questions. Recheck any statement here that depends on a file changed after the recorded date.

| Document                                                             | Read it when                                                                          |
| -------------------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| [project-overview.md](project-overview.md)                           | Starting any task. Repository map, architecture, data flow, baseline checks.          |
| [architecture/cpu.md](architecture/cpu.md)                           | Understanding blocks, clocking, reset, interrupts, Logisim and board differences.     |
| [architecture/datapath-control.md](architecture/datapath-control.md) | Working with bus codes, control bits, flags, microinstruction sequences.              |
| [architecture/isa.md](architecture/isa.md)                           | Encoding, semantics, cycles. Preliminary, with disagreements between implementations. |
| [hardware-revisions.md](hardware-revisions.md)                       | Comparing manufactured boards (`61b65db`) with current schematics.                    |
| [tooling/logisim.md](tooling/logisim.md)                             | Inspecting or simulating `logisim/*.circ`.                                            |
| [tooling/kicad.md](tooling/kicad.md)                                 | Inspecting schematics or boards, running ERC or DRC, exporting netlists.              |
| [review/findings.md](review/findings.md)                             | Looking up an F number, a finding outside the registry or an open question.           |
| [review/software-models.md](review/software-models.md)               | Using the emulator or the netlist simulator as evidence.                              |
| [review/simulation-results.md](review/simulation-results.md)         | Repeating or extending functional tests. Method, scope, reproduction programs.        |
| [review/roadmap.md](review/roadmap.md)                               | Planning or continuing the technical review.                                          |

## Status

2026-12-30: the digital architecture review of commit `776c4e7` is finished and reconciled with the bug registry (BUG-001 to BUG-016) as of `e7ee923`. Since the review, `db00d5d` fixed BUG-008 and `73fcc35` added the 74LS373 to the simulator. Next steps: answers to the open questions in [findings.md](review/findings.md), then the Logisim reference CPU from [roadmap.md](review/roadmap.md), then the KiCad review.

The architecture documents stay here until the maintainers approve the instruction set. After that, [isa.md](architecture/isa.md) is a candidate for `docs/`.

## Conventions

- Refer to defects by BUG number. F numbers are historical and are mapped in [findings.md](review/findings.md).
- Label statements as verified, assumed or open. Record the command or tool call behind a verified statement.
- Add the date and commit when recording results that can become stale.
- Link to source files instead of copying them.
- Keep one topic in one document. Update an entry rather than adding a second one.
- Write in English and format with `uv run mdformat .artifacts`.
