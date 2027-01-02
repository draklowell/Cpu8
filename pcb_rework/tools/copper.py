from collections import defaultdict

import pcbnew

LAYERS = {pcbnew.F_Cu: "F", pcbnew.B_Cu: "B"}
CURVE_ERROR = pcbnew.FromMM(0.01)
THERMAL_GAP = pcbnew.FromMM(0.48)
SOCKET_OVERHANG = pcbnew.FromMM(1.3)
CUT_DISTANCE = pcbnew.FromMM(1.4)
SAMPLE_STEP = pcbnew.FromMM(0.05)
MIN_SPOKE_AREA = 1e10

Point = tuple[float, float]


def to_mm(value: float) -> float:
    """Convert KiCad internal units to millimetres.

    Args:
        value: Length in internal units.

    Returns:
        Length rounded to a micrometre.
    """
    return round(pcbnew.ToMM(int(value)), 3)


def to_point(vector: pcbnew.VECTOR2I) -> Point:
    """Convert a KiCad position to millimetres.

    Args:
        vector: Position in internal units.

    Returns:
        X and Y in millimetres.
    """
    return to_mm(vector.x), to_mm(vector.y)


def build_svg_path(polygons: pcbnew.SHAPE_POLY_SET) -> str:
    """Convert polygons to SVG path data.

    Args:
        polygons: Outlines with optional holes.

    Returns:
        Path data in millimetres.
    """
    parts = []
    for i in range(polygons.OutlineCount()):
        rings = [polygons.Outline(i)] + [polygons.Hole(i, j) for j in range(polygons.HoleCount(i))]
        for ring in rings:
            points = [to_point(ring.CPoint(k)) for k in range(ring.PointCount())]
            parts.append("M" + "L".join(f"{x:g} {y:g}" for x, y in points) + "Z")
    return "".join(parts)


def build_polygons(
    item: pcbnew.BOARD_ITEM, layer: int, clearance: int = 0
) -> pcbnew.SHAPE_POLY_SET:
    """Convert the shape of a board item to polygons.

    Args:
        item: Pad, track, graphic or text.
        layer: Board layer of the shape.
        clearance: Distance added around the shape, in internal units.

    Returns:
        Filled outlines of the item.
    """
    polygons = pcbnew.SHAPE_POLY_SET()
    if isinstance(item, pcbnew.PCB_TEXT):
        item.TransformTextToPolySet(polygons, clearance, CURVE_ERROR, pcbnew.ERROR_INSIDE)
        return polygons
    item.TransformShapeToPolygon(polygons, layer, clearance, CURVE_ERROR, pcbnew.ERROR_INSIDE)
    polygons.Simplify()
    return polygons


class CopperGraph:
    """Electrical graph of the pads, tracks, vias and pour islands of one board.

    Item keys start with `pad`, `track`, `via` or `zone`. The number in `track` and `via` keys is
    the position in the track list of the board.

    Attributes:
        items: Board item for each key.
        pads: Pad keys for each named pin.
        links: Keys that touch each key.
        shapes: Copper shape for each key and layer.
        layers: Copper layers of each key.

    Args:
        board: Layout with filled zones.
    """

    def __init__(self, board: pcbnew.BOARD) -> None:
        self.items: dict[str, pcbnew.BOARD_ITEM] = {}
        self.pads: dict[str, list[str]] = defaultdict(list)
        self.links: dict[str, set[str]] = defaultdict(set)
        self.shapes: dict[tuple[str, int], pcbnew.SHAPE] = {}
        self.layers: dict[str, set[int]] = defaultdict(set)
        self._add_items(board)
        self._add_zones(board)
        for key, layer in self.shapes:
            self.layers[key].add(layer)
        self._link_items()

    def _add_items(self, board: pcbnew.BOARD) -> None:
        for i, pad in enumerate(board.GetPads()):
            self.items[f"pad{i}"] = pad
            if pad.GetNumber():
                reference = pad.GetParentFootprint().GetReference()
                self.pads[f"{reference}.{pad.GetNumber()}"].append(f"pad{i}")
        for i, track in enumerate(board.GetTracks()):
            kind = "via" if track.GetClass() == "PCB_VIA" else "track"
            self.items[f"{kind}{i}"] = track
        for key, item in self.items.items():
            for layer in board.GetEnabledLayers().CuStack():
                if item.IsOnLayer(layer):
                    self.shapes[key, layer] = item.GetEffectiveShape(layer)

    def _add_zones(self, board: pcbnew.BOARD) -> None:
        for i, zone in enumerate(board.Zones()):
            for layer in zone.GetLayerSet().CuStack():
                if zone.GetIsRuleArea() or not zone.HasFilledPolysForLayer(layer):
                    continue
                filled = zone.GetFilledPolysList(layer)
                for j in range(filled.OutlineCount()):
                    self.items[f"zone{i}-{layer}-{j}"] = zone
                    self.shapes[f"zone{i}-{layer}-{j}", layer] = filled.UnitSet(j)

    def _link_items(self) -> None:
        keys_by_net = defaultdict(list)
        for key, item in self.items.items():
            if item.GetNetCode():
                keys_by_net[item.GetNetCode()].append(key)
        for keys in keys_by_net.values():
            for i, first in enumerate(keys):
                for second in keys[i + 1 :]:
                    if self._is_touching(first, second):
                        self.links[first].add(second)
                        self.links[second].add(first)

    def _is_touching(self, first: str, second: str) -> bool:
        if first.startswith("zone") and second.startswith("zone"):
            return False
        if first.startswith("zone"):
            first, second = second, first
        return any(
            self.shapes[second, layer].Collide(self.shapes[first, layer], 0)
            for layer in self.layers[first] & self.layers[second]
        )

    def label_islands(self, removed: set[str], isolated: set[str]) -> dict[str, int]:
        """Label every item with its copper island after the cuts.

        Args:
            removed: Keys of removed tracks and vias.
            isolated: Keys of pads that are cut off from all copper.

        Returns:
            Island number for each remaining key.
        """
        labels: dict[str, int] = {}
        for start in self.items:
            if start in labels or start in removed:
                continue
            label = len(labels)
            labels[start] = label
            queue = [] if start in isolated else [start]
            while queue:
                for other in self.links[queue.pop()] - removed - isolated - labels.keys():
                    labels[other] = label
                    queue.append(other)
        return labels

    def find_branches(self, pad: str) -> list[list[str]]:
        """Find the copper that a pad no longer needs once it changes its net.

        A branch ends at the next pad, junction or pour. If it serves only one other pad, it
        includes all copper up to that pad. Stubs without a connection are skipped.

        Args:
            pad: Key of the pad.

        Returns:
            Track and via keys of each branch, starting at the pad.
        """
        branches = []
        at_pad = {key for key in self.links[pad] if key.startswith("track")}
        for first in sorted(at_pad):
            reached = self._collect_reached(first, {pad, *at_pad})
            ends = [key for key in reached if key.startswith(("pad", "zone"))]
            if len(ends) == 1 and ends[0].startswith("pad"):
                branches.append([key for key in reached if key != ends[0]])
                continue
            branch = [first]
            while True:
                seen = {pad, *branch} | (at_pad if len(branch) == 1 else set())
                following = sorted(self.links[branch[-1]] - seen)
                if len(following) != 1 or following[0].startswith(("pad", "zone")):
                    break
                branch.append(following[0])
            if len(branch) > 1 or following:
                branches.append(branch)
        return branches

    def _collect_reached(self, first: str, blocked: set[str]) -> list[str]:
        reached = [first]
        for key in reached:
            if not key.startswith(("pad", "zone")):
                reached += sorted(self.links[key] - blocked - set(reached))
        return reached

    def find_cut_point(self, pad: str, branch: list[str]) -> tuple[Point, int]:
        """Find a cut position on a branch between its pad and the next copper feature.

        Args:
            pad: Key of the pad.
            branch: Keys returned by `find_branches`.

        Returns:
            Position in millimetres and copper layer.
        """
        samples = self._sample_branch(pad, branch)
        obstacles = [
            shape
            for (key, layer), shape in self.shapes.items()
            if key.startswith(("pad", "via", "zone")) and layer == samples[0][1]
        ]
        clear: list[tuple[pcbnew.VECTOR2I, int]] = []
        for point, layer in samples:
            if not any(shape.Collide(point, 0) for shape in obstacles):
                clear.append((point, layer))
            elif clear:
                break
        point, layer = min(
            clear[: len(clear) // 2 + 1],
            key=lambda sample: abs((sample[0] - clear[0][0]).EuclideanNorm() - CUT_DISTANCE),
        )
        return to_point(point), layer

    def _sample_branch(self, pad: str, branch: list[str]) -> list[tuple[pcbnew.VECTOR2I, int]]:
        position = self.items[pad].GetPosition()
        samples = []
        for key in branch:
            if key.startswith("via"):
                break
            track = self.items[key]
            start, end = track.GetStart(), track.GetEnd()
            if (end - position).EuclideanNorm() < (start - position).EuclideanNorm():
                start, end = end, start
            steps = max(2, int(track.GetLength() / SAMPLE_STEP))
            for i in range(steps + 1):
                x = int(start.x + (end.x - start.x) * i / steps)
                y = int(start.y + (end.y - start.y) * i / steps)
                samples.append((pcbnew.VECTOR2I(x, y), track.GetLayer()))
            position = end
        return samples

    def find_spokes(self, pad: str) -> list[tuple[pcbnew.SHAPE_POLY_SET, int]]:
        """Extract the copper between a pad and the pours that touch it.

        Args:
            pad: Key of the pad.

        Returns:
            Shape and copper layer of each thermal spoke.
        """
        spokes = []
        for key in sorted(key for key in self.links[pad] if key.startswith("zone")):
            layer = next(iter(self.layers[key]))
            ring = build_polygons(self.items[pad], layer, THERMAL_GAP)
            ring.BooleanSubtract(build_polygons(self.items[pad], layer))
            ring.BooleanIntersection(self.shapes[key, layer])
            pieces = [ring.UnitSet(i) for i in range(ring.OutlineCount())]
            spokes += [(piece, layer) for piece in pieces if piece.Area() >= MIN_SPOKE_AREA]
        return spokes


def find_covering_socket(board: pcbnew.BOARD, point: Point) -> str | None:
    """Find the DIP socket that covers a point on the front side.

    Args:
        board: Layout to search.
        point: Position in millimetres.

    Returns:
        Reference of the socket, or None if the point is accessible.
    """
    position = pcbnew.VECTOR2I(*(pcbnew.FromMM(value) for value in point))
    for footprint in board.GetFootprints():
        if "DIP" not in str(footprint.GetFPID().GetLibItemName()):
            continue
        pads = footprint.Pads()
        body = pcbnew.BOX2I(pads[0].GetPosition(), pcbnew.VECTOR2I(0, 0))
        for pad in pads:
            body.Merge(pad.GetPosition())
        if body.GetInflated(SOCKET_OVERHANG).Contains(position):
            return footprint.GetReference()
    return None
