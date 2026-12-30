# PCB rework site

An interactive drawing of the fabricated boards and the hand changes that bring them to the current schematics. It shows the copper to cut, the jumpers to add and the parts to replace, with a list of steps for each board.

VCC, GND and the clock are available off the processor boards. Pins that need them are marked with the net name and have no jumper. The clock in these fixes is the inverted clock `~CLK` on backplane pin B73.

The site applies every fix that is already in the schematics, plus the correction of [BUG-007](../docs/bugs/BUG-007-instruction-latch-miswired.md). Bugs that the schematics do not fix are not included. See the [bug registry](../docs/bugs/README.md).

## Run

Docker with Compose 2.17 or newer is required. The first build downloads the KiCad image, which takes about 2.3 GB of disk space.

```bash
cd pcb_rework
docker compose up -d --build
```

The site is then at <http://localhost:8081>. By default it is reachable only from the same machine.

| Variable              | Default     | Purpose                                  |
| --------------------- | ----------- | ---------------------------------------- |
| `PORT`                | `8081`      | Host port.                               |
| `BIND`                | `127.0.0.1` | Host address. Use `0.0.0.0` for the LAN. |
| `SCHEMATICS_REVISION` | Empty       | Schematics commit shown on the site.     |

Build again after a change to the KiCad files. No generated data is stored in the repository.

## How it works

The build reads `../schematics` and runs these steps. It fails if any check fails.

1. `kicad-cli` exports the netlist of each schematic.
1. `tools/generate.py` compares the netlists with the layouts, then plans the cuts and jumpers. It applies them to a model of the copper and requires every net to match the target netlist.
1. `tools/verify.py` checks the result with KiCad. Cutting only at the marks must isolate every changed pin, and the number of open connections must equal the number of planned jumpers and external connections.
1. nginx serves `site/` and the generated data.

| File               | Content                                                                          |
| ------------------ | -------------------------------------------------------------------------------- |
| `tools/netlist.py` | Netlist reader.                                                                  |
| `tools/copper.py`  | Copper connectivity, cut positions and pour spokes.                              |
| `tools/plan.py`    | Rework plan. Contains the BUG-007 correction and the placement of the new parts. |
| `site/app.js`      | Drawing and step list. Contains the hand-written notes for each board.           |

When a schematic adds or replaces a part, add its placement in `tools/plan.py`. Review the notes in `site/app.js` after every change to the plan.

The tools use the Python 3.11 and `pcbnew` module of the KiCad image, so they do not run with `uv` and are not covered by `ty`.

The rework was checked only against the design files. It was not tested on a real board.
