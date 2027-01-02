import math
from collections import Counter, defaultdict

import pcbnew
from copper import (
    LAYERS,
    CopperGraph,
    Point,
    build_svg_path,
    find_covering_socket,
    to_point,
)
from netlist import Netlist, is_external, is_open, reference_of

PIN_PITCH = 2.54
INTERNAL_WIRE_COST = 0.1
LATCH_OUTPUTS = ["5", "6", "9", "12", "15", "16", "19"]
LATCH_INPUTS = ["4", "7", "8", "13", "14", "17", "18"]
BUG_007 = {
    "U5.2": "Net-(U5-D0)",
    "U5.3": "/~{InstructionReader}",
    **{f"U5.{pin}": f"unconnected-(U5-Pad{pin})" for pin in LATCH_OUTPUTS},
    **{f"U5.{pin}": "GND" for pin in LATCH_INPUTS},
}
CORRECTIONS = {"core_1": BUG_007}
REPLACED_PARTS = {"alu_hub": {"U4": (-52, 34), "U5": (-52, -34)}}
ADDED_PARTS = {"core_1": {"U5": {"pins": 20, "row": 7.62, "at": (210, 66), "near": "U4"}}}


def identify_bug(board_id: str, pin: str) -> str:
    """Identify the bug report that explains a changed pin.

    Args:
        board_id: Board identifier.
        pin: Changed pin.

    Returns:
        Bug identifier.
    """
    if board_id == "core_1":
        return "BUG-007" if pin in BUG_007 else "BUG-006"
    if reference_of(pin).startswith("TABLE"):
        return "BUG-002"
    return {"alu_hub": "BUG-003", "core_2": "BUG-005", "interface": "BUG-004"}[board_id]


def place_dip(pins: int, row: float, at: Point) -> dict[str, Point]:
    """Place the pins of an upright DIP package.

    Args:
        pins: Number of pins.
        row: Distance between the pin rows in millimetres.
        at: Position of pin 1.

    Returns:
        Position of each pin number.
    """
    x, y = at
    rows = [round(y + PIN_PITCH * i, 3) for i in range(pins // 2)]
    left = {str(i + 1): (x, row_y) for i, row_y in enumerate(rows)}
    right = {str(pins - i): (round(x + row, 3), row_y) for i, row_y in enumerate(rows)}
    return left | right


def connect_groups(groups: list[dict[str, Point]], new_pins: set[str]) -> list[tuple[str, str]]:
    """Join groups of pins into one net with the shortest set of wires.

    Wires between two pins of a new part cost less, so that a new part is chained internally and
    needs few wires to the board.

    Args:
        groups: Pin positions of each group that is already connected.
        new_pins: Pins of new parts.

    Returns:
        Start and end pin of each wire.
    """
    joined, waiting = dict(groups[0]), groups[1:]
    wires = []
    while waiting:
        _, start, end, index = min(
            (
                math.dist(position, target)
                * (INTERNAL_WIRE_COST if {start, end} <= new_pins else 1),
                start,
                end,
                index,
            )
            for index, group in enumerate(waiting)
            for start, position in group.items()
            for end, target in joined.items()
        )
        wires.append((start, end))
        joined |= waiting.pop(index)
    return wires


def find_mismatches(
    graph: CopperGraph,
    islands: dict[str, int],
    wires: list[tuple[str, str]],
    target: dict[str, str],
    sockets: set[str],
) -> list[str]:
    """Compare copper and wires with a netlist.

    Args:
        graph: Copper of the board.
        islands: Copper islands after the cuts.
        wires: Pins joined by jumpers and external connections.
        target: Expected net of each pin.
        sockets: Pads of removed parts, which carry no pin of the target netlist.

    Returns:
        Description of every open or shorted net.
    """
    parent: dict[int | str, int | str] = {}

    def find_root(node: int | str) -> int | str:
        while parent.setdefault(node, node) != node:
            node = parent[node]
        return node

    def locate(pin: str) -> int | str:
        if pin in islands:
            return islands[pin]
        pad = pin.removeprefix("old ")
        is_board_pad = pad != pin or (pin in graph.pads and pin not in sockets)
        return islands[graph.pads[pad][0]] if is_board_pad else pin

    for keys in graph.pads.values():
        for key in keys[1:]:
            parent[find_root(islands[key])] = find_root(islands[keys[0]])
    for start, end in wires:
        parent[find_root(locate(start))] = find_root(locate(end))
    nets_by_root, roots_by_net = defaultdict(set), defaultdict(set)
    for pin, net in target.items():
        if net:
            root = find_root(locate(pin))
            nets_by_root[root].add(net)
            roots_by_net[net].add(root)
    opens = [f"open: {net}" for net, roots in roots_by_net.items() if len(roots) > 1]
    shorts = [f"short: {sorted(nets)}" for nets in nets_by_root.values() if len(nets) > 1]
    return opens + shorts


class ReworkPlan:
    """Hand changes that bring one fabricated board to its target netlist.

    Attributes:
        cuts: Copper to remove, with the marks where a cut isolates the pad.
        jumpers: Wires to add.
        externals: Pins to connect to VCC, GND or the clock off the board. The connector pad names
            the net that the connection stands for.
        parts: New parts, with the pads of the part that they replace.
        changes: Pins of the layout that move to another net.
        targets: Target net of each pin of a new part.
        verified: Number of nets that match the target netlist.

    Args:
        board_id: Board identifier.
        board: Fabricated layout.
        graph: Copper of the layout.
        netlist: Netlist of the current schematic.
    """

    def __init__(
        self, board_id: str, board: pcbnew.BOARD, graph: CopperGraph, netlist: Netlist
    ) -> None:
        self.cuts: list[dict] = []
        self.jumpers: list[dict] = []
        self.externals: list[dict] = []
        self.parts: list[dict] = []
        self._board_id = board_id
        self._board = board
        self._graph = graph
        self._values = netlist.values
        self._target = netlist.nets | CORRECTIONS.get(board_id, {})
        self._replaced = REPLACED_PARTS.get(board_id, {})
        self._added = ADDED_PARTS.get(board_id, {})
        pads = {pin: graph.items[keys[0]] for pin, keys in graph.pads.items()}
        self._current = {pin: pad.GetNetname() for pin, pad in pads.items()}
        self._position = {pin: to_point(pad.GetPosition()) for pin, pad in pads.items()}
        self._solderable = {pin for pin, pad in pads.items() if pad.GetDrillSize().x}
        self._sockets = {pin for pin in pads if reference_of(pin) in self._replaced}
        self._changed = [pin for pin in self._target if self._is_changed(pin)]
        self._moved = [
            pin for pin in self._changed if reference_of(pin) not in {*self._replaced, *self._added}
        ]
        self._removed: set[str] = set()
        self._isolated: set[str] = set()
        self._via_landings: dict[str, str] = {}

        missing = set(self._values) - {reference_of(pin) for pin in pads}
        if missing != set(self._added):
            raise ValueError(f"{board_id}: no placement for the new parts {sorted(missing)}")
        for pin in self._moved:
            self._isolate(pin)
        self._islands = graph.label_islands(self._removed, self._isolated)
        self._replace_parts()
        self._wire_nets(self._add_parts())
        self.changes = [
            {"pin": pin, "old": self._current[pin], "new": self._target[pin]}
            for pin in self._changed
            if pin in self._current
        ]
        self.targets = {pin: self._target[pin] for part in self.parts for pin in part["pins"]}
        self.verified = self._verify()

    def _is_changed(self, pin: str) -> bool:
        before, after = self._current.get(pin, ""), self._target[pin]
        return before != after and not (is_open(before) and is_open(after))

    def _isolate(self, pin: str) -> None:
        has_landing = any(
            self._current[other] == self._current[pin] and other not in self._moved
            for other in self._solderable
        )
        for pad in self._graph.pads[pin]:
            self._isolated.add(pad)
            for branch in self._graph.find_branches(pad):
                if branch[0] not in self._removed:
                    self._cut_branch(pin, pad, branch, has_landing)
            spokes = self._graph.find_spokes(pad)
            if spokes:
                marks = [to_point(shape.BBox().GetCenter()) for shape, _ in spokes]
                paths = [build_svg_path(shape) for shape, _ in spokes]
                self._add_cut(pin, spokes[0][1], marks, spokes=paths)

    def _cut_branch(self, pin: str, pad: str, branch: list[str], has_landing: bool) -> None:
        names = {key: name for name, keys in self._graph.pads.items() for key in keys}
        ends = [
            names[key]
            for item in branch
            for key in sorted(self._graph.links[item])
            if key in names and names[key] != pin
        ]
        toward = ends[0] if ends else None
        if not has_landing:
            via = next(key for key in branch if key.startswith("via"))
            branch = branch[: branch.index(via)]
            self._via_landings[via] = self._current[pin]
            self._position[via] = to_point(self._graph.items[via].GetPosition())
            toward = None
        self._removed.update(branch)
        mark, layer = self._graph.find_cut_point(pad, branch)
        self._add_cut(pin, layer, [mark], tracks=branch, toward=toward)

    def _add_cut(
        self,
        pin: str,
        layer: int,
        marks: list[Point],
        tracks: list[str] | None = None,
        spokes: list[str] | None = None,
        toward: str | None = None,
    ) -> None:
        is_front = layer == pcbnew.F_Cu
        self.cuts.append(
            {
                "pin": pin,
                "net": self._current[pin],
                "bug": identify_bug(self._board_id, pin),
                "l": LAYERS[layer],
                "toward": toward,
                "tracks": tracks or [],
                "spokes": spokes or [],
                "marks": marks,
                "under": find_covering_socket(self._board, marks[0]) if is_front else None,
            }
        )

    def _replace_parts(self) -> None:
        for reference, (dx, dy) in self._replaced.items():
            old = {pin: at for pin, at in self._position.items() if reference_of(pin) == reference}
            new = {pin: (x + dx, y + dy) for pin, (x, y) in old.items()}
            self.parts.append(
                {"ref": reference, "value": self._values[reference], "pins": new, "old": old}
            )
            for pin in old:
                net = self._target[pin]
                if is_open(net):
                    continue
                if is_external(net):
                    self._add_external(pin, net, new[pin], self._find_connector_pad(net))
                    continue
                socket = pin
                if self._is_changed(pin):
                    socket = next(pad for pad in sorted(self._sockets) if self._current[pad] == net)
                self.jumpers.append(
                    {
                        "from": pin,
                        "to": f"old {socket}",
                        "net": net,
                        "bug": identify_bug(self._board_id, pin),
                        "kind": "straight" if socket == pin else "changed",
                        "a": new[pin],
                        "b": old.get(socket) or self._position[socket],
                    }
                )

    def _add_parts(self) -> dict[str, Point]:
        nominal = dict(self._position)
        for reference, spec in self._added.items():
            anchor = next(
                at for pin, at in self._position.items() if reference_of(pin) == spec["near"]
            )
            for at, positions in ((spec["at"], self._position), (anchor, nominal)):
                for number, place in place_dip(spec["pins"], spec["row"], at).items():
                    positions[f"{reference}.{number}"] = place
            pins = {pin: at for pin, at in self._position.items() if reference_of(pin) == reference}
            self.parts.append(
                {"ref": reference, "value": self._values[reference], "pins": pins, "old": {}}
            )
        return nominal

    def _find_connector_pad(self, net: str) -> str:
        pads = [
            pin
            for pin, name in self._target.items()
            if name == net and pin in self._graph.pads and pin not in self._solderable
        ]
        sizes = Counter(self._islands.values())
        return max(pads, key=lambda pin: sizes[self._islands[self._graph.pads[pin][0]]])

    def _add_external(self, pin: str, net: str, at: Point, connector: str) -> None:
        is_repair = pin not in self._changed and pin in self._solderable - self._sockets
        source = pin
        if is_repair:
            source = next(other for other in self._moved if self._current[other] == net)
        self.externals.append(
            {
                "pin": pin,
                "net": net,
                "bug": identify_bug(self._board_id, source),
                "kind": "repair" if is_repair else "changed",
                "at": at,
                "connector": connector,
            }
        )

    def _wire_nets(self, nominal: dict[str, Point]) -> None:
        if self._replaced:
            return
        new_pins = {pin for part in self.parts for pin in part["pins"]}
        affected = {self._target[pin] for pin in self._changed}
        affected |= {self._current[pin] for pin in self._moved}
        for net in sorted(net for net in affected if not is_open(net)):
            groups: dict[int | str, dict[str, Point]] = defaultdict(dict)
            for pin, name in [*self._target.items(), *self._via_landings.items()]:
                if name != net or (pin in self._graph.pads and pin not in self._solderable):
                    continue
                key = self._graph.pads[pin][0] if pin in self._graph.pads else pin
                groups[self._islands.get(key, pin)][pin] = nominal[pin]
            if is_external(net):
                connector = self._find_connector_pad(net)
                supplied = groups.pop(self._islands[self._graph.pads[connector][0]])
                for pin, _ in connect_groups([supplied, *groups.values()], set()):
                    self._add_external(pin, net, self._position[pin], connector)
                continue
            ordered = sorted(groups.values(), key=len, reverse=True)
            for wire in connect_groups(ordered, new_pins):
                start, end = sorted(wire, key=lambda pin: pin not in self._changed)
                is_repair = start not in self._changed
                source = start
                if is_repair:
                    source = next(pin for pin in self._moved if self._current[pin] == net)
                self.jumpers.append(
                    {
                        "from": start,
                        "to": end,
                        "net": net,
                        "bug": identify_bug(self._board_id, source),
                        "kind": "repair" if is_repair else "changed",
                        "a": self._position[start],
                        "b": self._position[end],
                    }
                )

    def _verify(self) -> int:
        untouched = self._graph.label_islands(set(), set())
        problems = find_mismatches(self._graph, untouched, [], self._current, set())
        wires = [(jumper["from"], jumper["to"]) for jumper in self.jumpers]
        wires += [(external["pin"], external["connector"]) for external in self.externals]
        problems += find_mismatches(self._graph, self._islands, wires, self._target, self._sockets)
        if problems:
            raise ValueError(f"{self._board_id}: {problems}")
        return len({net for net in self._target.values() if not is_open(net)})
