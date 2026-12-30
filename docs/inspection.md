# CADSTAR inspection

Run `make setup` once. Run the following from the checkout or any subdirectory. Add `--json` to any query. Use `--help` for its arguments.

```bash
uv run dragonfly inspect modules
uv run dragonfly inspect module alu_hub
uv run dragonfly inspect component alu_hub U10
uv run dragonfly inspect pin alu_hub U10 13
uv run dragonfly inspect net alu_hub 'Net-(BC1-ALUZO)'
```

The pin query returns the exact net and its other terminals. The net query includes the requested pin as well. The source for this example is [the original export](../simulator/netlists/alu_hub.frp#L263).

```json
{
  "schema_version": 1,
  "module": "alu_hub",
  "source": "simulator/netlists/alu_hub.frp",
  "reference": "U10",
  "number": "13",
  "net": "Net-(BC1-ALUZO)",
  "connections": [
    {
      "component": "BC1",
      "pin": "A60"
    },
    {
      "component": "Zero1",
      "pin": "1"
    }
  ],
  "exit_code": 0
}
```

## Query contract

| Arguments after `inspect`    | Structured result                                                                          |
| ---------------------------- | ------------------------------------------------------------------------------------------ |
| `modules`                    | `modules` with each file stem, relative `source` and `available` flag                      |
| `module MODULE`              | `components` with reference, value and footprint, plus `nets` with name and terminal count |
| `component MODULE REFERENCE` | Original declaration and `pins` with each number, net and peer connections                 |
| `pin MODULE REFERENCE PIN`   | Reference, pin number, net and peer connections                                            |
| `net MODULE NAME`            | Original net name and every terminal in file order                                         |

Module names come from the exporter's output paths and local CADSTAR files in the same directory. Use exact, case-sensitive identifiers. Keep leading zeros and prefixes in pin strings. Quote net names containing shell punctuation. Use `--` before positional arguments that start with a dash and put `--json` before the separator.

The [JSON envelope](../DEVELOPMENT.md#json-and-exit-codes) uses schema version 1. Single-board reports include `module` and checkout-relative `source`. Lists follow file order except for module discovery, which sorts by path. Diagnostics go to stderr. An unknown module, reference, pin or net returns 2. A configured module without its export returns 3. A malformed or unreadable file returns 1. Failures include an `error` string with `--json`.

## Scope

Inspection reads the existing export without invoking KiCad. Run `make netlists` only when you intend to replace tracked files. A report describes the named file at read time. It cannot establish whether the export matches a newer schematic.

The parser retains resistors, capacitors, test points, unknown part values and declarations with no recorded connections. An empty exported field stays an empty string. A component without terminal records has an empty pin list. A missing pin record gives no evidence about whether the physical pin exists or floats.

Results describe one board. The CLI makes no assumptions about pin function, direction, signal level or connections on another board. Simulator-specific resistor merging and component filtering happen after raw parsing.
