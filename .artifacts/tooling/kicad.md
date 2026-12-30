# KiCad tooling

Verified on macOS arm64 on 2026-12-30 with KiCad 10.0.9.

## Versions

Schematics use format `20250114`, boards `20241229`, both written by KiCad 9. KiCad 9 or newer is required. KiCad 10.0.9 reads all files. Do not save tracked files from KiCad 10 without deciding on a format upgrade.

## MCP server

The repository already configured [Seeed-Studio/kicad-mcp-server](https://github.com/Seeed-Studio/kicad-mcp-server) at `eecfc0786f10b1f908d1a80d4e9149aa48a93513`, limited to eight inspection tools. Setup and a smoke test are in [DEVELOPMENT.md](../../DEVELOPMENT.md#kicad-inspection). This configuration was kept unchanged. It connects in Claude Code. GitHub reports no licence for the repository.

More popular servers exist, for example `mixelpixx/KiCAD-MCP-Server` (MIT) and `lamaalrajih/kicad-mcp` (MIT). They were not evaluated because the existing server plus `kicad-cli` covers the review. The pinned server also contains `run_erc`, `run_drc`, `get_symbol_details` and `trace_hierarchical_connection`, which the allowlist hides. They were not tested.

## Capability matrix

| Capability                      | Status            | Tool and evidence                                                                              |
| ------------------------------- | ----------------- | ---------------------------------------------------------------------------------------------- |
| Read `.kicad_sch`, list symbols | Verified          | MCP `list_schematic_components`: 26 on `pc`                                                    |
| Pins and nets                   | Verified          | MCP `generate_netlist`, then `get_netlist_components` or `get_netlist_nets`                    |
| Trace a pin                     | Verified          | MCP `trace_netlist_connection`: `pc` `U5.1` is `/DATA5` with `U3.1`, `U6.7`, `U7.7`, `BC1.A56` |
| Power and clock nets            | Verified          | MCP `get_netlist_nets` with a regular expression. Long nets are cut after 10 terminals.        |
| Hierarchical sheets             | Not testable      | The project has none                                                                           |
| Custom symbols                  | Verified          | Symbols embedded in each schematic resolve. The library table does not, see below.             |
| ERC, DRC, schematic parity      | Verified          | `kicad-cli`, not available through the MCP allowlist                                           |
| Export netlists                 | Verified          | MCP writes temporary XML. `kicad-cli` writes any supported format.                             |
| Trace across boards             | Needs development | `BC1` pins must be joined through the backplane. The simulator does this for its eight boards. |
| Board statistics and footprints | Verified          | MCP `get_pcb_statistics`, `list_pcb_footprints`                                                |

Known inaccuracies of the MCP server:

- `list_pcb_footprints` reports 0 pads for every footprint.
- `get_schematic_info` reported 41 nets on `pc`. The exported netlist has 124.
- `get_netlist_nets` prints the total number of nets even when a filter is applied.

Use the exported netlist as the reference for connectivity.

## ERC and DRC

Checks on the tracked projects are dominated by configuration noise. Six project `sym-lib-table` files refer to `cpu816symbols.kicad_sym` by absolute path on other machines. Three boards that use the custom symbols have no table. A fresh KiCad installation also has no global library tables.

Run checks on a copy with corrected tables and a private configuration directory. This changes neither the repository nor the user configuration:

```bash
app=/Applications/KiCad/KiCad.app/Contents
work="$PWD/build/kicad"
mkdir -p "$work/config/10.0"
cp -R schematics "$work/"
cp "$app/SharedSupport/template/"{sym,fp}-lib-table "$work/config/10.0/"
for table in "$work"/schematics/*/sym-lib-table
do
    sed -E 's#"[^"]*cpu816symbols.kicad_sym"#"${KIPRJMOD}/../cpu816symbols.kicad_sym"#' \
        "$table" > "$table.new" && mv "$table.new" "$table"
done
export KICAD_CONFIG_HOME="$work/config"
board="$work/schematics/core_1/core_1"
"$app/MacOS/kicad-cli" sch erc --format json --severity-all -o "$work/erc.json" "$board.kicad_sch"
"$app/MacOS/kicad-cli" pcb drc --schematic-parity --format json --severity-all \
    -o "$work/drc.json" "$board.kicad_pcb"
```

The snippet uses macOS paths. Remove `build/kicad` before repeating it after a schematic change. Results are in [findings.md](../review/findings.md).

ERC checks one board at a time and pin types come from the symbols. It cannot see contention or undriven nets across the backplane. No electrical or timing simulation is available.
