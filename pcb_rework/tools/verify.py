import json
import logging
import sys
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

import pcbnew
from copper import LAYERS, build_polygons, to_point
from generate import BOARDS

logger = logging.getLogger("verify")

CUT_RADIUS = pcbnew.FromMM(0.45)


def name_pads(board: pcbnew.BOARD) -> dict[str, pcbnew.PAD]:
    """Index the pads of a board by pin.

    Args:
        board: Layout to index.

    Returns:
        Pad for each pin.
    """
    return {
        f"{pad.GetParentFootprint().GetReference()}.{pad.GetNumber()}": pad
        for pad in board.GetPads()
    }


def cut_copper(board: pcbnew.BOARD, net: int, layer: int, marks: list) -> pcbnew.SHAPE_POLY_SET:
    """Remove a disc of copper at every cut mark of one layer.

    Args:
        board: Fabricated layout.
        net: Net code of the copper.
        layer: Copper layer.
        marks: Cut positions in millimetres.

    Returns:
        Remaining copper of the net on the layer.
    """
    copper = pcbnew.SHAPE_POLY_SET()
    for item in [*board.GetPads(), *board.GetTracks()]:
        if item.GetNetCode() == net and item.IsOnLayer(layer):
            copper.Append(build_polygons(item, layer))
    for zone in board.Zones():
        if zone.GetNetCode() == net and zone.HasFilledPolysForLayer(layer):
            copper.Append(zone.GetFilledPolysList(layer))
    copper.Simplify()
    for x, y in marks:
        disc = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_CIRCLE)
        center = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
        disc.SetFilled(True)
        disc.SetWidth(0)
        disc.SetCenter(center)
        disc.SetEnd(center + pcbnew.VECTOR2I(CUT_RADIUS, 0))
        copper.BooleanSubtract(build_polygons(disc, layer))
    return copper


def find_reached(board: pcbnew.BOARD, pin: str, cuts: list[dict]) -> list[str]:
    """Find the pads and vias that a pin still reaches after cutting only at the marks.

    Args:
        board: Fabricated layout.
        pin: Pin that must be isolated.
        cuts: Planned cuts of the board.

    Returns:
        Names of the pads and vias that are still connected.
    """
    pads = name_pads(board)
    pad = pads[pin]
    landings = {name: other for name, other in pads.items() if name != pin}
    landings |= {
        f"via at {to_point(track.GetPosition())}": track
        for track in board.GetTracks()
        if track.GetClass() == "PCB_VIA"
    }
    reached = []
    for layer, side in LAYERS.items():
        marks = [mark for cut in cuts if cut["l"] == side for mark in cut["marks"]]
        copper = cut_copper(board, pad.GetNetCode(), layer, marks)
        pieces = [copper.UnitSet(i) for i in range(copper.OutlineCount())]
        piece = next(piece for piece in pieces if piece.Collide(pad.GetPosition(), 0))
        reached += [
            name
            for name, other in landings.items()
            if other.GetNetCode() == pad.GetNetCode()
            and other.IsOnLayer(layer)
            and piece.Collide(other.GetPosition(), 0)
        ]
    return reached


def count_missing_connections(board: pcbnew.BOARD, plan: dict) -> int:
    """Count the wires that KiCad needs after the cuts and net changes.

    Changes the board in memory.

    Args:
        board: Fabricated layout.
        plan: Generated data of the board.

    Returns:
        Number of open connections between pads of the layout.
    """
    tracks = list(board.GetTracks())
    pads = name_pads(board)
    for key in {key for cut in plan["cuts"] for key in cut["tracks"]}:
        board.Delete(tracks[int(key.lstrip("trackvi"))])
    for change in plan["changes"]:
        net = board.FindNet(change["new"])
        if net is None:
            net = pcbnew.NETINFO_ITEM(board, change["new"])
            board.Add(net)
        pads[change["pin"]].SetNet(net)
    board.BuildConnectivity()
    return board.GetConnectivity().GetUnconnectedCount(False)


def find_problems(path: str, schematics: Path, data: Path) -> list[str]:
    """Check the rework of one board without the code that planned it.

    Boards with replaced parts have no cuts, and the new parts are not in the layout. Their wires
    are checked only by the planner.

    Args:
        path: Layout path below the schematics directory without suffix.
        schematics: Directory with the KiCad projects.
        data: Directory with the generated JSON files.

    Returns:
        Description of every failed check.
    """
    board_id = Path(path).name
    plan = json.loads((data / f"{board_id}.json").read_text())
    if not plan["cuts"]:
        return []
    board = pcbnew.LoadBoard(str(schematics / f"{path}.kicad_pcb"))
    problems = [
        f"{board_id}: {change['pin']} still reaches {reached}"
        for change in plan["changes"]
        if (reached := find_reached(board, change["pin"], plan["cuts"]))
    ]
    pins = name_pads(board)
    wires = [
        jumper
        for jumper in plan["jumpers"]
        if all(end in pins or end.startswith("via") for end in (jumper["from"], jumper["to"]))
    ]
    externals = [external for external in plan["externals"] if external["pin"] in pins]
    planned = len(wires) + len(externals)
    missing = count_missing_connections(board, plan)
    if missing != planned:
        problems.append(f"{board_id}: KiCad needs {missing} connections, the plan has {planned}")
    logger.info(
        "%s: %d pins, %d wires and %d external connections checked",
        board_id,
        len(plan["changes"]),
        len(wires),
        len(externals),
    )
    return problems


def main() -> int:
    """Verify all generated boards.

    Returns:
        Exit code, 1 if any check failed.
    """
    parser = ArgumentParser(description="Check the planned rework with KiCad.")
    parser.add_argument("schematics", type=Path, help="directory with the KiCad projects")
    parser.add_argument("data", type=Path, help="directory with the generated JSON files")
    arguments = parser.parse_args()
    check = partial(find_problems, schematics=arguments.schematics, data=arguments.data)
    with ProcessPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(check, [path for path, _ in BOARDS]))
    problems = [problem for result in results for problem in result]
    for problem in problems:
        logger.error(problem)
    return 1 if problems else 0


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
        stream=sys.stdout,
        force=True,
    )
    sys.exit(main())
