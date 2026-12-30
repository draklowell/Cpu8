# Dragonfly API design

## Available today

`uv run dragonfly --help` lists the executable interface. [Doctor](../DEVELOPMENT.md#dragonfly-cli) checks prerequisites and artifacts. [Inspection](inspection.md) reads checked-in CADSTAR files. Both work from subdirectories of an editable checkout.

| Python entry                                     | Responsibility                                                                                                              |
| ------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------- |
| `dragonfly.doctor.doctor(root)`                  | Return ordered checks for the checkout. `exit_code(checks)` evaluates readiness.                                            |
| `dragonfly.netlist.list_modules(root)`           | Discover exporter targets and extra files, including availability and relative paths.                                       |
| `dragonfly.netlist.inspect_module(module, root)` | Read one source into a `Module`. Use `.component(reference)`, `.pin(reference, number)` and `.net(name)` for exact queries. |
| `simulator/simulator/engine/cadstar.py`          | `parse_raw(text)` reads declarations and terminal records in file order.                                                    |
| `dragonfly.cli` and `dragonfly.inspection_cli`   | Adapt arguments, human output and JSON. Application functions accept Python data and never print or exit.                   |

See [the CLI examples](inspection.md) for executable commands. Keep one CADSTAR reader. The simulator loader uses the simulator parser to merge resistor networks, filter parts and instantiate IC models. A raw query reads the earlier representation. A terminal consists of two strings scoped by the module stem. Module names come from `simulator/export.py`. Simulator runtime names use the prefixes in `simulator/config.py`. Map the two by export path. Preserve the raw name alongside the runtime name.

## Planned Python interfaces

Every function below raises `NotImplementedError`. The command forms are proposals. They are absent from the executable parser. Source files contain the typed signatures, argument details and implementation tasks. Each row describes one use case.

| Planned command                                                                    | Application function            | Boundary and result                                                                                                                   |
| ---------------------------------------------------------------------------------- | ------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| `inspect instruction OPCODE --table CSV`                                           | `microcode.inspect_instruction` | Read one `Instruction` row with mnemonic, cycle range and CSV origin. Keep separate tables for each producer.                         |
| `netlist export MODULE --output FILE`                                              | `exports.export_netlist`        | Resolve the configured schematic, call `simulator.export.export` with explicit paths and return the new file.                         |
| `netlist validate FILE`                                                            | `exports.validate_netlist`      | Check records, references and conflicting assignments. Return ordered findings.                                                       |
| `netlist diff LEFT RIGHT`                                                          | `exports.compare_netlists`      | Compare part declarations and terminal membership independently of export order and timestamps. Return all changes.                   |
| `microcode generate --output DIR`                                                  | `microcode.generate_microcode`  | Invoke the existing compiler in an isolated directory and return generated paths. Keep `make microcode` as the developer entry point. |
| `microcode decode WORD --components FILE`                                          | `microcode.decode_microcode`    | Interpret a hex control word in logical ROM byte order using the matching reader and writer IDs.                                      |
| `microcode inspect OPCODE --tables DIR --sign S --carry C --zero Z --interrupt I`  | `microcode.inspect_microcode`   | Return addressed words for one complete input context. Flags are 0 or 1.                                                              |
| `microcode validate DIR --instruction-table CSV`                                   | `microcode.validate_microcode`  | Cross-check images, selectors, instruction coverage and cycle metadata.                                                               |
| `trace physical MODULE REF PIN [--backplane MAP]`                                  | `signals.trace_physical`        | Follow copper and identified connector wiring. Return board-qualified terminals.                                                      |
| `trace logical MODULE REF PIN --direction DIRECTION --context CAPTURE --tick N`    | `signals.trace_logical`         | Resolve modeled dependencies under specific enable and clock conditions at one tick.                                                  |
| `trace observed CAPTURE NETWORK --start N --stop N`                                | `signals.observe_signal`        | Select recorded driver and state changes from simulator chunks.                                                                       |
| `run ROM --backend BACKEND --tables PATH --limit N --output DIR`                   | `execution.run_program`         | Produce a bounded `Run` containing a trace and manifest.                                                                              |
| `trace inspect FILE --start N --count N`                                           | `trace.inspect_trace`           | Read an instruction window as ordered samples.                                                                                        |
| `trace diff LEFT RIGHT --field NAME`                                               | `trace.compare_traces`          | Find the first unmatched record or different instruction field.                                                                       |
| `waveform inspect FILE --signal NAME --start N --stop N`                           | `trace.inspect_waveform`        | Return VCD entry values and changes in the source timescale.                                                                          |
| `waveform diff LEFT RIGHT --map FILE --anchors L R --duration-ps N`                | `trace.compare_waveforms`       | Compare channel pairs from two explicit event times over a common window.                                                             |
| `verify instruction LEFT RIGHT --ordinal N --field NAME`                           | `verify.verify_instruction`     | Check one dynamic instruction from fetch through completion in two recorded runs.                                                     |
| `verify module MODULE LEFT RIGHT --input REF PIN --output-pin REF PIN --edges L R` | `verify.verify_module`          | Check sampled outputs for matched inputs on a board using mapped captures.                                                            |
| `verify program LEFT RIGHT --field NAME`                                           | `verify.verify_program`         | Check aligned runs through termination, including missing events and stop reasons.                                                    |

Use `drivers` or `loads` for DIRECTION. Select `emulator` or `simulator` for BACKEND. Use explicit file arguments relative to the caller and project defaults relative to the checkout. Parse opcode bytes as decimal or `0x` hexadecimal. Preserve pin strings. Repeat field, signal and terminal selectors in priority order. CLI adapters resolve file names and selectors to the typed arguments. Run comparisons take manifest paths. Generation, export and execution require fresh destinations. Publish verified outputs only after successful completion.

## Call boundaries

- CLI code calls the application functions in the table. Keep command registration explicit. Load KiCad, compiler and execution adapters only when the selected operation needs them.
- Use `Finding` for a single file and location. Use `Difference` to carry left and right evidence for netlist, trace and verification changes. A board diff uses field paths such as a reference and a pin. Trace comparisons add native indices. A missing record keeps its absent side empty.
- Keep local physical neighbors scoped by the file stem. Derive logical dependencies from the IC model, captured context and requested direction. Select actual state and driver changes from a recorded `WaveformChunk` stream. An absent model or trace is an input error.
- Reuse bounded ROM runs and parsed samples in verification. Keep conversion from C++ logs, simulator ticks and VCD events in their respective adapters. A service or MCP host can pass the same typed inputs without importing command parsers.

## Existing tools and evidence

- Use `cpua --object`, `cpul` and `cpu_objdump` for assembly, relocation, linking and object inspection. The assembler already supports preprocessing and flat ROMs. Add no wrapper until a workflow needs shared dependency tracking or a reproducible build manifest.
- Compare the assembler CSV used by `asm_toolchain/src/tools/gen_encode_table.py`, `emulator/instructions/table.csv` and generated `microcode/bin/table.csv` by opcode. The existing disassembler needs a ROM and address to decode operands. An opcode row alone cannot supply operand bytes or prove instruction semantics.
- `microcode/generate.py` writes files at import time. Run it in a controlled working directory. Reuse the address layout from the compiler context and the control fields from `code()`. Carry and interrupt address bits are inverted. The step begins at bit 11. Each logical image splits into two 32 KiB tables. Check the simulator loader's eight physical images and `components.json` before decoding.
- Cross-board tracing requires a reviewed connector map. Backplane and bus connector models associate network names with connector pins. Validate physical associations separately. Raw names that happen to match across boards prove nothing about wiring. Stop at unknown IC behavior or unsupported control states.
- `emulator/src/emulate.cpp` accepts a CSV, flat binary, instruction budget and verbosity. TRACE prints a fetch address and selected register observations. A terminal status dump alone cannot establish every intermediate state. `SimulationEngine.load()` consumes the module list, EEPROM tables and ROM bytes. Its `tick()` method returns a `WaveformChunk` with drivers, network states, logs and variables. Preserve the configured initialization and startup ticks.
- The debugger's `CPUState` and instruction step methods can supply architectural snapshots once the completion boundary is validated. Default register zeros do not prove sampling. Keep only observed fields. The debug package uses simulator-local imports, so isolate it behind a backend adapter.
- `simulator/simulate_vcd.py` writes a VCD with aliases. `periphery/join.py` aligns hardware CSV captures by clock and produces a VCD. Retain channel provenance, anchor offsets, timescale and unknown or high impedance states. The simulator's waveform file methods are unfinished. Reuse the in-memory chunk for simulator observations and a VCD reader for saved captures.

## Evidence and comparison rules

The CLI owns the version 1 envelope, diagnostics and exit codes. A future MCP adapter can call the same Python functions. Keep paths relative to the checkout when possible. Serialize paths as strings, bytes as ordered hexadecimal pairs and observations in source order. A future run manifest records ROM and table hashes, netlists, backend revision, reset and input settings, timebase, limits and stop reason. Preserve source paths for both sides.

`comparison.Finding` identifies a validation rule, artifact and location. `trace.Sample` records the native coordinate, unit and observed fields. `comparison.Difference` records the two sources, native positions, field and values. Reserve null for absent records. Keep unknown, floating and conflicting values distinct. Compare by increasing aligned position, then requested field order. Check missing records and coverage before declaring equality. A completed comparison returns the first difference or `None` for agreement over the declared scope. Neither implementation has reference status.

- **Instruction**. Match reset state, input bytes, dynamic ordinal, fetch PC and opcode. Compare sampled architectural state at completion. Include flags and writes only when both producers record them. A loop may visit the same PC many times.
- **Module**. Bind actual terminals to probes, match input vectors at equivalent clock edges and compare selected outputs after settling. A missing stimulus, ambiguous alias or unknown sample boundary makes the result inconclusive.
- **Program**. Check ROM identity, startup and external input schedule. Align completed instructions across backends. Report the first mismatched PC, opcode, register, observable effect or stop event. Distinguish a truncated capture from a halt. Raw simulator ticks and emulator instructions have different units.
- **Waveforms**. Normalize timescales, widths and aliases, then align explicit markers and compare transitions on a half-open interval. Record both native times. Report insufficient coverage explicitly. An observed change does not establish its cause.

Keep stdout deterministic and put diagnostics on stderr. Return 0 for completed success, 1 for malformed inputs, tool failures or inconclusive evidence, 2 for bad arguments and 3 for missing requirements. Reserve 4 for a completed verification with a mismatch. A descriptive diff may contain changes and still succeed. Include the original tool status in failure details.

## Implementation order and open decisions

1. Validate raw exports and implement file diffs. Review connector mapping and the handling of renamed nets before cross-board traversal.
1. Compare opcode tables and verify microcode packing against known words. Decide which artifact versions belong together before exposing generation.
1. Build bounded backend adapters and capture provenance. Choose an instruction boundary and the minimum common observable fields before comparing executions.
1. Add windowed trace and VCD readers. Specify clock anchors, probe maps and sampling windows using real captures. Logical dependency tracing needs model-specific enable rules.
1. Verify one instruction with a hand-checked fixture, then a bounded program. Verify modules independently once matched input vectors and settling criteria exist.
