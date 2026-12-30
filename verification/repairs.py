from dataclasses import dataclass

from simulator.engine.cadstar import RawNetlist


@dataclass(frozen=True)
class Repair:
    """Rework that a bug report documents for one board.

    Attributes:
        bug: Identifier of the report in docs/bugs.
        board: Module prefix.
        symptom: Two pins that share a net only while the bug is present.
        moves: Pins mapped to another pin of the net they must join, or None to disconnect.
        parts: Added components mapped to their type.
    """

    bug: str
    board: str
    symptom: tuple[str, str]
    moves: dict[str, str | None]
    parts: dict[str, str]


def connect_rom_write_enable(board: str, number: int) -> Repair:
    """Build the BUG-002 rework that connects pin 27 of one ROM to VCC.

    Args:
        board: Module prefix.
        number: Number of the ROM.

    Returns:
        The rework of one ROM.
    """
    rom = f"TABLE{number}"
    return Repair("BUG-002", board, (f"{rom}.27", f"{rom}.14"), {f"{rom}.27": f"{rom}.28"}, {})


REPAIRS = {
    "logisim": [],
    "schematic": [
        Repair(
            "BUG-007",
            "C1",
            ("U5.5", "U5.10"),
            {"U5.3": "DECODER1.17", "U5.2": "U4.2"}
            | {f"U5.{pin}": None for pin in (5, 6, 9, 12, 15, 16, 19)}
            | {f"U5.{pin}": "U5.10" for pin in (4, 7, 8, 13, 14, 17, 18)},
            {},
        ),
    ],
    "pcb": [
        *(connect_rom_write_enable("C3", number) for number in range(1, 7)),
        *(connect_rom_write_enable("C2", number) for number in range(7, 9)),
        Repair(
            "BUG-003",
            "ALU",
            ("U4.1", "U6.15"),
            {
                "U4.1": "U6.19",
                "U4.22": "U6.18",
                "U4.20": "U6.17",
                "U4.18": "U6.16",
                "U5.2": "U1.15",
                "U5.23": "U1.14",
                "U5.21": "U1.13",
                "U5.19": "U1.12",
                "U5.1": "U6.15",
                "U5.22": "U6.14",
                "U5.20": "U6.13",
                "U5.18": "U6.12",
            },
            {},
        ),
        Repair("BUG-004", "I", ("U4.12", "U4.13"), {"U4.12": "BC1.A57"}, {}),
        Repair(
            "BUG-005",
            "C2",
            ("U5.11", "BC1.B74"),
            {
                "U3.11": "U1.8",
                "U3.12": "BC1.B73",
                "U5.11": None,
                "U3.13": "BC1.B74",
                "U5.12": "R2.2",
                "U5.13": "R2.2",
            },
            {},
        ),
        Repair(
            "BUG-006",
            "C1",
            ("U4.2", "DECODER1.17"),
            {
                "U4.2": "U5.19",
                "U5.2": "DECODER1.17",
                "U5.11": "BC1.B73",
                "U5.20": "DECODER1.24",
            }
            | {f"U5.{pin}": "DECODER1.12" for pin in (1, 3, 4, 5, 6, 7, 8, 9, 10)},
            {"U5": "74LS573"},
        ),
    ],
}


def apply_repairs(boards: dict[str, RawNetlist], repairs: list[Repair]) -> dict[str, RawNetlist]:
    """Rewire copies of the boards as described in the bug reports.

    A repair is skipped when its symptom is absent, so it has no effect after the design is
    fixed.

    Args:
        boards: Raw netlists keyed by the module prefix.
        repairs: Reworks to apply in order.

    Returns:
        New netlists that share nothing with the originals.
    """
    result = {
        name: RawNetlist(dict(board.components), {k: list(v) for k, v in board.nets.items()})
        for name, board in boards.items()
    }
    for repair in repairs:
        components, nets = result[repair.board]
        if not is_affected(boards[repair.board], repair):
            continue
        for reference, kind in repair.parts.items():
            components.setdefault(reference, (kind, ""))
        for pin, target in repair.moves.items():
            terminal = split_pin(pin)
            destination = find_net(nets, target) if target else None
            if destination is not None and terminal in nets[destination]:
                continue
            for terminals in nets.values():
                if terminal in terminals:
                    terminals.remove(terminal)
            if target and destination is None:
                destination = f"rework-{repair.bug}-{target}"
                nets[destination] = [split_pin(target)]
            if destination:
                nets[destination].append(terminal)
    return result


def split_pin(pin: str) -> tuple[str, str]:
    """Split a pin name into the form used by netlists.

    Args:
        pin: Reference and pin number joined by a dot.

    Returns:
        Reference and pin number.
    """
    reference, number = pin.split(".")
    return reference, number


def find_net(nets: dict[str, list[tuple[str, str]]], pin: str) -> str | None:
    """Look up the net of a pin.

    Args:
        nets: Net names mapped to terminals.
        pin: Reference and pin number joined by a dot.

    Returns:
        The net name, or None for an unconnected pin.
    """
    terminal = split_pin(pin)
    return next((name for name, terminals in nets.items() if terminal in terminals), None)


def is_affected(board: RawNetlist, repair: Repair) -> bool:
    """Check whether a board still shows the wiring that a repair corrects.

    U5 on core_1 needs the part type as well, because its pins 5 and 10 share GND on a correct
    74LS573.

    Args:
        board: Raw netlist of the board that the repair changes.
        repair: Documented rework.

    Returns:
        True while the faulty connection exists.
    """
    left, right = repair.symptom
    if repair.bug == "BUG-007" and board.components.get("U5", ("", ""))[0] != "74LS373":
        return False
    net = find_net(board.nets, left)
    return net is not None and net == find_net(board.nets, right)
