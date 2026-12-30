# Logisim tooling

Verified on macOS arm64 on 2026-12-30.

## Setup

```bash
make logisim
```

The `make logisim` target and the `logisim` entry of `.mcp.json` may be missing in a checkout, because they are delivered separately from this document. The versions and sources below are sufficient for a manual setup.

The target writes only to the ignored `build/logisim/` directory:

- Logisim-evolution 5.1.0 JAR, checked against its published SHA-256.
- The current Temurin JDK 21, about 200 MB, installed through `install-jdk`. The exact patch release is not pinned. Nothing is installed system-wide.
- Working copies of `main.circ` and `dragonfly.circ` without the `file#7400lib.circ` line.

Rerun it after editing a tracked `.circ` file. Approve the `logisim` server from `.mcp.json` when Claude Code asks, then check `/mcp`. Pass absolute paths to `build/logisim/main.circ`. The paths in `.mcp.json` assume the default `BUILD_DIR`. Codex is not configured for this server.

The working copies are required. No component refers to `7400lib.circ`, but loading it raises an "old file format" dialog, which fails with `HeadlessException` or blocks.

## Versions

Project files declare `3.9.0dev`. Releases 3.9.0, 4.0.0, 5.0.0 and 5.1.0 open them with identical component counts. On 3.9.0, 4.0.0 and 5.1.0 the `ALU` circuit passed the same 256 vectors, computed from an independent 74181 model and covering every `Sel`, `Mode` and `Carry` combination. Other circuits were not compared across versions. Do not save tracked files from 5.x without deciding on a format upgrade.

## Selected server

[virsi/logisim-mcp](https://github.com/virsi/logisim-mcp) at `b6a2e88e9128af046fba148c5cc0ce8b2c9c2ab7`, MIT. The source was read before use. It runs Java as a subprocess with timeouts, has no network code and caches one compiled helper in `~/.cache/logisim-mcp`. The upstream server exposes 33 tools. `.mcp.json` removes all but ten that do not write project files. `LOGISIM_HEADLESS=0` is set because `--test-vector` needs AWT. On Linux this needs a display or Xvfb (not tested).

| Candidate                                                                     | Reason not selected                                                                                                            |
| ----------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| `afishyke/Logisim-Evolution-MCP-Server` (MIT)                                 | Best debugger, but its file access uses `/proc` and fails on macOS. Needs Node and rejects `file#` libraries. Pinned to 4.0.0. |
| `anhduckkzz/logisim-live-mcp`                                                 | Requires a running GUI and injects a Java agent. Live editing is outside the review scope. Not run.                            |
| `SalihAwesome/logisim-toolkit`                                                | Targets 3.9.0 but has no licence and no stepping tool for arbitrary sequential circuits. Not run.                              |
| `None-wu/logisim-mcp`, `naczo5/logisim-mcp-plus`, `Craftiee/circuitarium-mcp` | Offer no internal state access according to their documentation. Not run.                                                      |

## Capability matrix

| Capability                                                | Status            | Evidence and limits                                                                                         |
| --------------------------------------------------------- | ----------------- | ----------------------------------------------------------------------------------------------------------- |
| Open `.circ`, list circuits                               | Verified          | `read_circuit_file`, `list_circuits`: 13 circuits                                                           |
| Component inventory                                       | Verified          | `count_components`: 419 components, counted by Logisim                                                      |
| Component properties                                      | Partial           | `describe_circuit` shows position, width and select size. Read the XML for all attributes.                  |
| Pins, nets, connectivity                                  | Partial           | Static geometry. Ports of TTL parts and subcircuits are not modelled, so nets touching them are incomplete. |
| Wires                                                     | Partial           | Counts only. Coordinates are in the XML.                                                                    |
| Set inputs, read outputs                                  | Verified          | `verify_truth_table`, `run_test_vector` on `ALU`                                                            |
| Advance a clock                                           | Verified          | `simulate_sequential` drove `StepCounter` for 9 rows. `<tick>` ran on `Main`.                               |
| Automated vectors                                         | Verified          | A deliberately wrong vector was reported as failed                                                          |
| Detect undriven outputs                                   | Verified          | Disabled `ALU` output read as `UUUU UUUU`                                                                   |
| Floating and shorted net check                            | Unreliable        | `check_circuit_drc` reports false floating inputs around the 74181 and tunnels in `ALU`                     |
| Export results                                            | Verified          | `simulate_tty` returns tables. `FlagRegister` alone produced 4.5 MB, so use it only for small inputs.       |
| Export a complete netlist                                 | Needs development | See below                                                                                                   |
| Internal CPU registers, RAM load, closed-loop program run | Needs development | Not offered by the selected server. Feasibility verified below.                                             |
| Image rendering                                           | Unavailable       | Not offered by the selected server                                                                          |

Read values from a sequential run by giving an expected value that is wrong. Failure text contains the actual value. Use `x` to ignore an output. Never treat a clean or failing `check_circuit_drc` result as evidence without checking the circuit.

## Internal state: feasibility result

The file `native/LogisimBridge.java` from `afishyke/Logisim-Evolution-MCP-Server` at `b2c73596abb8f4ce9b713192a00c5f2305a887e9` runs on macOS without its Node layer. It needs the 4.0.0 JAR. It fails to compile on 3.9.0 and simulation fails on 5.1.0 because of thread ownership.

```bash
java -Djava.awt.headless=true -cp logisim-evolution-4.0.0-all.jar LogisimBridge.java
```

It reads one JSON request per line on stdin. Operations used: `open`, `trace`, `memory`, `loadMemory` and `inspect`. `inspect` returned real port names and coordinates for the 74181.

A scratch script opened circuit `CPU`, held `NotReset` low for one clock, then supplied `DataIn` from a byte array whenever `MR` was high and toggled `Clk`. It did not handle writes. Useful signals:

- `Accumulator/Register@520,410:0`, `FlagRegister/Register@430,540:0`
- `ProgramCounter/Counter@510,580:0` (low byte), `StepCounter/Step`
- `InstructionRegister/Instruction`, `Address`, `MR`, `MW`, `NotHalt`

Program `03 2A 8B 05 DD` (`ldi ac, 0x2A`, `addi 0x05`, `hlt`) gave:

| Model                               | AC     | PC                | Halt               |
| ----------------------------------- | ------ | ----------------- | ------------------ |
| Logisim 4.0.0                       | `0x2F` | `0x05` (low byte) | After 17 clocks    |
| Netlist simulator, tracked netlists | `0x2F` | `0x0005`          | Iteration 17       |
| Emulator                            | `0x2F` | `0x0005`          | 14 cycles reported |

Simulate `CPU`, not `Main`, for programs. `Main` stays in reset because its button and DIP switch cannot be driven by these tools.

## Alternatives for the missing capabilities

No custom server was added. The choice is open:

1. A Python MCP adapter around the bridge above. Smallest step. Requires keeping the 4.0.0 JAR and vendoring an MIT file.
1. A project-owned Java helper on 5.1.0, called from a `dragonfly` subcommand. More code, usable from CI and any agent.
1. Upstream contributions: macOS file access in `afishyke`, or signal paths in `virsi`.
1. Logisim `--test-vector` only. No new code, limited to pins of one circuit.

Option 2 fits differential testing best. Option 1 is enough for interactive review.
