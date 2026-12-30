import json
import logging
import sys
from argparse import ArgumentParser
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

import pcbnew
from copper import LAYERS, CopperGraph, build_polygons, build_svg_path, to_mm, to_point
from netlist import read_netlist
from plan import ReworkPlan

logger = logging.getLogger("rework")

BOARDS = [
    ("alu_hub/alu_hub", "ALU hub"),
    ("core_1/core_1", "Core 1"),
    ("core_2/core_2", "Core 2"),
    ("core_3/core_3", "Core 3"),
    ("interface/interface", "Interface"),
    ("program_counter/pc", "Program counter"),
    ("stack_pointer/step_counter", "Stack pointer"),
    ("register_file_accum/register_file_accum", "Register file"),
    ("backplane/backplane", "Backplane"),
]


def describe_copper(graph: CopperGraph, functions: dict[str, str]) -> dict:
    """Describe the copper of a board for the drawing.

    Args:
        graph: Copper of the board.
        functions: Pin functions from the schematic.

    Returns:
        Tracks, vias and pads with their nets, and the pour outline of each layer.
    """
    tracks, vias, pads = [], [], []
    zones: dict[str, str] = defaultdict(str)
    for key, item in graph.items.items():
        net = item.GetNetname()
        if key.startswith("track"):
            ends = *to_point(item.GetStart()), *to_point(item.GetEnd())
            layer = LAYERS.get(item.GetLayer(), "I")
            tracks.append([key, layer, *ends, to_mm(item.GetWidth()), net])
        elif key.startswith("via"):
            size, drill = item.GetWidth(pcbnew.F_Cu), item.GetDrillValue()
            vias.append([key, *to_point(item.GetPosition()), to_mm(size), to_mm(drill), net])
        elif key.startswith("pad"):
            layer = pcbnew.F_Cu if item.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu
            pin = f"{item.GetParentFootprint().GetReference()}.{item.GetNumber()}"
            drill = to_mm(item.GetDrillSize().x)
            pads.append(
                {
                    "pin": pin,
                    "net": net,
                    "fn": functions.get(pin, ""),
                    "d": build_svg_path(build_polygons(item, layer)),
                    "at": to_point(item.GetPosition()),
                    "drill": drill,
                    "l": "T" if drill else LAYERS[layer],
                }
            )
        else:
            layer = next(iter(graph.layers[key]))
            zones[LAYERS.get(layer, "I")] += build_svg_path(graph.shapes[key, layer])
    return {"tracks": tracks, "vias": vias, "pads": pads, "zones": zones}


def describe_board(board: pcbnew.BOARD) -> dict:
    """Describe the outline and front silkscreen of a board.

    Args:
        board: Layout to describe.

    Returns:
        Bounding box in millimetres and SVG path data.
    """
    outline = pcbnew.SHAPE_POLY_SET()
    board.GetBoardPolygonOutlines(outline)
    box = outline.BBox()
    graphics = list(board.GetDrawings())
    for footprint in board.GetFootprints():
        graphics += footprint.GraphicalItems()
        graphics += [field for field in footprint.GetFields() if field.IsVisible()]
    silkscreen = [
        build_svg_path(build_polygons(item, pcbnew.F_SilkS))
        for item in graphics
        if item.IsOnLayer(pcbnew.F_SilkS)
    ]
    return {
        "box": [
            to_mm(value) for value in (box.GetX(), box.GetY(), box.GetWidth(), box.GetHeight())
        ],
        "outline": build_svg_path(outline),
        "silk": "".join(silkscreen),
    }


def log_plan(board_id: str, plan: ReworkPlan) -> None:
    """Log every planned cut and wire.

    Args:
        board_id: Board identifier.
        plan: Rework of the board.
    """
    kinds = Counter(jumper["kind"] for jumper in plan.jumpers)
    logger.info(
        "%s: %d changed pins, %d cuts, %d new wires, %d repair wires, %d unchanged wires, "
        "%d external connections, %d nets match",
        board_id,
        len(plan.changes),
        len(plan.cuts),
        kinds["changed"],
        kinds["repair"],
        kinds["straight"],
        len(plan.externals),
        plan.verified,
    )
    for cut in plan.cuts:
        logger.info("%s: cut %s at %s, layer %s", board_id, cut["pin"], cut["marks"], cut["l"])
    for jumper in plan.jumpers:
        if jumper["kind"] != "straight":
            logger.info("%s: %s to %s, %s", board_id, jumper["from"], jumper["to"], jumper["net"])
    for external in plan.externals:
        logger.info("%s: %s to external %s", board_id, external["pin"], external["net"])


def generate_board(entry: tuple[str, str], schematics: Path, netlists: Path, output: Path) -> dict:
    """Plan the rework of one board and write its drawing data.

    Args:
        entry: Layout path below the schematics directory without suffix, and board title.
        schematics: Directory with the KiCad projects.
        netlists: Directory with the exported netlists.
        output: Directory for the JSON files.

    Returns:
        Index entry with the board identifier, title and applied bug fixes.
    """
    path, title = entry
    board_id = Path(path).name
    board = pcbnew.LoadBoard(str(schematics / f"{path}.kicad_pcb"))
    netlist = read_netlist(netlists / f"{board_id}.net")
    graph = CopperGraph(board)
    plan = ReworkPlan(board_id, board, graph, netlist)
    log_plan(board_id, plan)
    data = {
        "id": board_id,
        "title": title,
        **describe_board(board),
        **describe_copper(graph, netlist.functions),
        "cuts": plan.cuts,
        "jumpers": plan.jumpers,
        "externals": plan.externals,
        "parts": plan.parts,
        "changes": plan.changes,
        "targets": plan.targets,
        "verified": plan.verified,
    }
    (output / f"{board_id}.json").write_text(json.dumps(data, separators=(",", ":")))
    bugs = sorted({item["bug"] for item in plan.cuts + plan.jumpers + plan.externals})
    return {"id": board_id, "title": title, "bugs": bugs}


def main() -> None:
    """Generate the drawing data of all boards."""
    parser = ArgumentParser(description="Plan the board rework and write the site data.")
    parser.add_argument("schematics", type=Path, help="directory with the KiCad projects")
    parser.add_argument("netlists", type=Path, help="directory with the exported netlists")
    parser.add_argument("output", type=Path, help="directory for the JSON files")
    parser.add_argument("--revision", default="", help="schematics commit shown on the site")
    arguments = parser.parse_args()
    arguments.output.mkdir(parents=True, exist_ok=True)
    generate = partial(
        generate_board,
        schematics=arguments.schematics,
        netlists=arguments.netlists,
        output=arguments.output,
    )
    with ProcessPoolExecutor(max_workers=4) as pool:
        boards = list(pool.map(generate, BOARDS))
    index = {"revision": arguments.revision, "boards": boards}
    (arguments.output / "index.json").write_text(json.dumps(index))


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
        stream=sys.stdout,
        force=True,
    )
    main()
