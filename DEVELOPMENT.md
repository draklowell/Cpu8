# Development

Run `make setup` from the repository root with Git, Make and uv on PATH. It installs Python 3.14, synchronizes the locked environment and installs the Git hook. Run setup again after pulling dependency changes. The ty hook checks the whole project on every commit.

## Commands

| Command                                    | Effect                                                                                                                   |
| ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------ |
| `make build`                               | Build both CMake projects with CMake 3.30 or newer and a C++20 compiler. Override `BUILD_DIR` or `BUILD_TYPE` as needed. |
| `make asm`                                 | Build the assembler, linker and object dumper in `build/asm_toolchain/bin`.                                              |
| `make emulator`                            | Build the emulator in `build/emulator`.                                                                                  |
| `make microcode`                           | Regenerate the simulator tables and ROM images in `microcode/bin`.                                                       |
| `make netlists`                            | Replace the eight tracked CADSTAR netlists in `simulator/netlists` using KiCad CLI.                                      |
| `make test`                                | Generate microcode and run the CLI and simulator tests with the current netlists.                                        |
| `make kicad-export`                        | Write fresh netlists and KiCad ERC and DRC reports to `build` with the pinned KiCad container. Requires Docker.          |
| `make verify`                              | Verify the Logisim model, the schematics and the PCB layouts. See [docs/verification.md](docs/verification.md).          |
| `make lint`, `make typecheck`              | Run Ruff or ty.                                                                                                          |
| `make format-check`, `make markdown-check` | Check Python or Markdown formatting.                                                                                     |
| `make -k check`                            | Run all four quality checks and report failures.                                                                         |
| `make format`                              | Rewrite Python and Markdown files in place.                                                                              |

Use a disposable checkout for `make netlists` and `uv run pre-commit run --all-files` when collecting a baseline. Run `make test` before exporting to test the checked-in netlists.

## Dragonfly CLI

Run these commands from the project root or a subdirectory after `make setup`:

```bash
uv run dragonfly --help
uv run dragonfly --version
uv run dragonfly doctor --help
uv run dragonfly doctor
uv run dragonfly doctor --json
```

The editable installation resolves project files relative to the Python package. With the project environment activated, use `dragonfly` directly. Make owns setup, builds, generation and tests. Dragonfly reports the current state of the checkout. It runs version probes and reads files. It never runs the suggested Make targets.

Use [CADSTAR inspection](docs/inspection.md) to look up original board connections.

### Reading the report

- Required tools include Python, uv, Git, Make, CMake and the C++ compiler selected by `CXX` or `c++`. Python and CMake versions are checked against project constraints. Other tool probes check availability. The compiler probe does not compile a sample.
- KiCad CLI is optional for using checked-in netlists. Exporting new netlists requires it. The probe follows the existing exporter's platform-specific lookup.
- Source checks cover C++ paths listed on their own lines in the CMake files and the schematic and PCB pairs for the exported modules and backplane. Restore missing sources before following build suggestions.
- Build checks look for executable files under the default `build/` directory. Custom build directories and multi-configuration generator layouts fall outside this check.
- Generated checks count nonempty netlists from the exporter and the eight 32 KiB EEPROM tables used by the simulator. Counts describe files present on disk. They do not establish freshness.

### JSON and exit codes

`--json` writes one object to stdout. Diagnostics go to stderr. The object contains `schema_version` (1) and `exit_code`. A completed doctor report includes an ordered `checks` array, even when a required tool is missing. Each check has five string fields:

| Field        | Meaning                                                   |
| ------------ | --------------------------------------------------------- |
| `name`       | Display name of the check                                 |
| `group`      | `required`, `optional`, `source`, `build` or `generated`  |
| `status`     | `ok`, `missing`, `incompatible`, `not_built` or `unknown` |
| `detail`     | Observed version, path, count or failure information      |
| `suggestion` | Make command or an empty string                           |

Help and version requests return `help` or `version`. Argument and operation errors return an `error` string. A missing or incompatible prerequisite takes precedence over an inconclusive probe.

| Exit | Meaning                                                                                                   |
| ---: | --------------------------------------------------------------------------------------------------------- |
|    0 | Required tools and sources are available. Optional tools and generated or compiled outputs may be absent. |
|    1 | Inspection failed or a required tool probe was inconclusive.                                              |
|    2 | Invalid arguments.                                                                                        |
|    3 | A required tool or project input is missing or incompatible.                                              |

## KiCad inspection

The project uses [KiCad MCP 0.1.0](https://github.com/Seeed-Studio/kicad-mcp-server/tree/eecfc0786f10b1f908d1a80d4e9149aa48a93513) at revision `eecfc0786f10b1f908d1a80d4e9149aa48a93513`. See the [upstream installation guide](https://github.com/Seeed-Studio/kicad-mcp-server/blob/eecfc0786f10b1f908d1a80d4e9149aa48a93513/docs/CLIENTS.md). Both clients use the same uv command. The first launch installs the server into a separate cached environment. PCB inspection uses the text parser when KiCad Python bindings are unavailable.

Run the following from the repository root to check KiCad and start the configured server directly. On macOS the CLI is inside the KiCad application bundle. Set `KICAD_CLI` to the executable path if automatic discovery fails.

```bash
if [ "$(uname)" = Darwin ]
then
    /Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli version
else
    kicad-cli version
fi
uv run python -c 'import json, os, pathlib
server = json.loads(pathlib.Path(".mcp.json").read_text())["mcpServers"]["kicad"]
os.execvp(server["command"], [server["command"], *server["args"]])'
```

The server waits for MCP messages on stdio. Stop it with Ctrl+C after startup. The upstream entry point exposes editing tools. Both project configurations apply a FastMCP allowlist before starting stdio. Only eight inspection tools are visible. `generate_netlist` writes temporary XML for connectivity queries. It takes no destination argument.

Open the repository in Codex and trust the project to load `.codex/config.toml`. Check `/mcp` in the session. In Claude Code, approve the project server from `.mcp.json` and check `/mcp`. Use `claude mcp list` to see pending approvals.

Run these tool calls in either client with absolute file paths:

1. Call `list_schematic_components` with `file_path` pointing to `schematics/program_counter/pc.kicad_sch`. Expect 26 components.
1. Call `generate_netlist` with the same path as `schematic_path`. Copy the returned XML path.
1. Call `trace_netlist_connection` with that `netlist_path`, `reference="U5"` and `pin_number="1"`. Check for `/DATA5` and `U3` pin 1.
1. Call `get_pcb_statistics` with `file_path` pointing to `schematics/program_counter/pc.kicad_pcb`.
