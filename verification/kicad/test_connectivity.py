from dataclasses import dataclass
from pathlib import Path

import pytest
from simulator.engine.cadstar import RawNetlist

from verification.circuit import Circuit, Wire
from verification.netlists import BOARDS, ROOT, SCHEMATICS, iterate_terminals, read_layout

BACKPLANE = SCHEMATICS / "backplane" / "backplane.kicad_pcb"
SLOTS = [f"MOD{number}" for number in range(1, 9)]
SUPPLIES = ("VCC", "GND")
HEADER_INPUTS = {f"PAD2.{pin}" for pin in (2, *range(4, 12), 15, 16, 18)}
HEADER_GROUNDS = {"1", "3", "19", "20", "21", "38"}
OPEN_GROUNDS = {"C3": {"A41", "B41"}}
UNUSED_FLIP_FLOP = {f"C1:U3.{pin}" for pin in (11, 12, 13, 14)}
GERBERS = {
    "alu": BOARDS["ALU"][1],
    "backplane": BACKPLANE,
    "core_1": BOARDS["C1"][1],
    "core_2": BOARDS["C2"][1],
    "core_3": BOARDS["C3"][1],
    "interface": BOARDS["I"][1],
    "pc": BOARDS["PC"][1],
    "register_accum": BOARDS["REG"][1],
    "stack": BOARDS["SP"][1],
}
COMPONENT_LABELS = {
    "memory": "mem",
    "sphigh": "sph",
    "splow": "spl",
    "pchigh": "pch",
    "pclow": "pcl",
    "temporaryhigh": "argh",
    "temporarylow": "argl",
    "accum": "ac",
    "xh": "xh",
    "yl": "yl",
    "yh": "yh",
    "zl": "zl",
    "zh": "zh",
    "flags": "fr",
}
LABELS = (
    {f"{label}reader": f"l{name}" for label, name in COMPONENT_LABELS.items()}
    | {f"{label}writer": f"r{name}" for label, name in COMPONENT_LABELS.items()}
    | {f"{prefix}{i}": f"data{i}" for prefix in ("bus", "d") for i in range(8)}
    | {
        "memwrite": "lmem",
        "memread": "rmem",
        "load_fr": "lfr",
        "out_fr": "rfr",
        "pass": "rac",
        "instructionreader": "linst",
        "addrhighin": "ladrh",
        "addrlowin": "ladrl",
        "constantwriter": "rconst",
        "aluwriter": "ralu",
        "intack": "rintc",
        "zeroin": "aluzo",
        "carryin": "aluco",
        "signin": "aluso",
        "irq": "intreq",
        "alucarryin": "aluci",
        "update_fr": "frupd",
        "flagsupdate": "frupd",
        "scclear": "scclr",
        "pcincrement": "pcinc",
        "spdecrement": "spdec",
        "spincrement": "spinc",
        "accumshiftleft": "acshleft",
        "accumshiftright": "acshright",
        "shl": "acshleft",
        "shr": "acshright",
        "intenable": "inte",
        "intdisable": "intd",
        "addrdecrement": "adrdec",
        "addrdec": "adrdec",
        "addrincrement": "adrinc",
        "addrinc": "adrinc",
    }
)


@dataclass(frozen=True)
class Pinout:
    """Pin functions of one IC type according to its datasheet.

    All pins except the outputs and the two supply pins are inputs. The supply is the last pin.

    Attributes:
        size: Number of pins.
        outputs: Output pins separated by spaces.
        enable: Active-low output enable pin, or None for outputs that always drive.
    """

    size: int
    outputs: str
    enable: str | None = None


PINOUTS = {
    "00": Pinout(14, "3 6 8 11"),
    "02": Pinout(14, "1 4 10 13"),
    "04": Pinout(14, "2 4 6 8 10 12"),
    "109": Pinout(16, "6 7 9 10"),
    "138": Pinout(16, "7 9 10 11 12 13 14 15"),
    "154": Pinout(24, "1 2 3 4 5 6 7 8 9 10 11 13 14 15 16 17"),
    "161": Pinout(16, "11 12 13 14 15"),
    "181": Pinout(24, "9 10 11 13 14 15 16 17"),
    "193": Pinout(16, "2 3 6 7 12 13"),
    "245": Pinout(20, "2 3 4 5 6 7 8 9 11 12 13 14 15 16 17 18", "19"),
    "273": Pinout(20, "2 5 6 9 12 15 16 19"),
    "373": Pinout(20, "2 5 6 9 12 15 16 19", "1"),
    "573": Pinout(20, "12 13 14 15 16 17 18 19", "1"),
    "574": Pinout(20, "12 13 14 15 16 17 18 19", "1"),
    "28C256": Pinout(28, "11 12 13 15 16 17 18 19", "22"),
}
TRANSCEIVER_SIDES = {False: range(2, 10), True: range(11, 19)}


@dataclass(frozen=True)
class Pin:
    """One pin of an IC with its electrical function.

    Attributes:
        name: Board, reference and number, such as "C1:U3.2".
        wire: Connected node across all boards, or None for an open pin.
        is_output: Whether the pin can drive the node.
        is_input: Whether the pin reads the node.
        supply: Required power level, or None for a signal pin.
        enable: Node that enables the output, or None when it always drives.
    """

    name: str
    wire: Wire | None
    is_output: bool
    is_input: bool
    supply: bool | None
    enable: Wire | None

    @property
    def board(self) -> str:
        """Module prefix of the board that holds the IC."""
        return self.name.split(":")[0]


def mark_boards(**bugs: str) -> list:
    """List the CPU boards as test parameters.

    Args:
        **bugs: Known bug by module prefix.

    Returns:
        Module prefixes, marked where a bug is known.
    """
    return [
        pytest.param(board, marks=pytest.mark.bug(bugs[board])) if board in bugs else board
        for board in BOARDS
    ]


def describe_pins(circuit: Circuit, board: str, netlist: RawNetlist) -> list[Pin]:
    """Assign datasheet functions to all IC pins of a board.

    A transceiver with a fixed direction has inputs on one side. With a switched direction all
    data pins are both inputs and outputs.

    Args:
        circuit: All boards joined by the backplane.
        board: Module prefix.
        netlist: Raw netlist of the board.

    Returns:
        Pins of all ICs, including open pins.
    """
    wires = {
        (reference, pin): circuit.wires.get(f"{board}:{net}")
        for reference, pin, net in iterate_terminals(netlist)
    }
    pins = []
    for reference, (kind, _) in netlist.components.items():
        pinout = PINOUTS.get(kind.removeprefix("74LS").removeprefix("74HC"))
        if pinout is None:
            continue
        outputs = set(pinout.outputs.split())
        inputs = {str(i) for i in range(1, pinout.size)} - outputs - {str(pinout.size // 2)}
        if kind.endswith("245"):
            direction = wires.get((reference, "1"))
            if direction is not None and direction.supply is not None:
                driven = {str(i) for i in TRANSCEIVER_SIDES[direction.supply]}
                inputs |= outputs - driven
                outputs = driven
            else:
                inputs |= outputs
        enable = wires.get((reference, pinout.enable)) if pinout.enable else None
        if enable is not None and enable.supply is False:
            enable = None
        pins += [
            Pin(
                f"{board}:{reference}.{number}",
                wires.get((reference, str(number))),
                str(number) in outputs,
                str(number) in inputs,
                {pinout.size: True, pinout.size // 2: False}.get(number),
                enable,
            )
            for number in range(1, pinout.size + 1)
        ]
    return pins


@pytest.fixture(scope="module")
def circuit(boards: dict[str, RawNetlist]) -> Circuit:
    """Join all unmodified boards by the backplane.

    Args:
        boards: Unmodified boards.

    Returns:
        The connected boards.
    """
    return Circuit(boards)


@pytest.fixture(scope="module")
def pins(circuit: Circuit, boards: dict[str, RawNetlist]) -> list[Pin]:
    """Describe the IC pins of all boards.

    Args:
        circuit: Boards joined by the backplane.
        boards: Unmodified boards.

    Returns:
        Pins of all ICs.
    """
    return [pin for name, board in boards.items() for pin in describe_pins(circuit, name, board)]


@pytest.fixture(scope="module")
def driven_wires(circuit: Circuit, pins: list[Pin]) -> dict[Wire, set[str]]:
    """Collect everything that can set the level of a node.

    Args:
        circuit: Boards joined by the backplane.
        pins: Pins of all ICs.

    Returns:
        Names of outputs, header inputs, power rails and pull-ups by node.
    """
    drivers = {
        wire: {
            name
            for name, is_present in {
                "supply": wire.supply is not None,
                "pull-up": wire.is_pulled_up,
            }.items()
            if is_present
        }
        for wire in circuit.unique_wires()
    }
    for pad in HEADER_INPUTS:
        drivers[circuit.pads[pad]].add(pad)
    for pin in pins:
        if pin.is_output and pin.wire is not None:
            drivers[pin.wire].add(pin.name)
    return drivers


@pytest.fixture(scope="module")
def slots() -> dict[str, dict[str, str]]:
    """Read the nets of all backplane slots from the layout.

    KiCad compares this layout with its schematic in test_design_rules.

    Returns:
        Net names by connector pin and slot.
    """
    nets: dict[str, dict[str, str]] = {}
    for reference, pin, net in iterate_terminals(read_layout(BACKPLANE)):
        if reference in SLOTS:
            nets.setdefault(pin, {})[reference] = net
    return nets


def normalize_label(net: str) -> str:
    """Reduce a net name to the signal name used on the backplane.

    Args:
        net: Net name of a board or of the backplane.

    Returns:
        Lowercase name without the polarity mark.
    """
    label = net.removeprefix("Net-(BC1-").removesuffix(")") if net.startswith("Net-") else net
    label = label.translate(str.maketrans("", "", "/~{}")).lower()
    return LABELS.get(label, label)


def read_gerber_pads(directory: Path) -> set[tuple[str, str, str]]:
    """Read the pad nets that the outer copper layers record as X2 attributes.

    Args:
        directory: Directory with the fabrication files of one board.

    Returns:
        Reference, pin and net of every connected pad.
    """
    pads = set()
    for layer in directory.glob("*[FB]_Cu.gbr"):
        attributes: dict[str, str] = {}
        for line in layer.read_text().splitlines():
            if line.startswith("%TD"):
                attributes = {}
            elif line.startswith(("%TO.P,", "%TO.N,")):
                attributes[line[4]] = line[6:].removesuffix("*%")
            elif line.endswith("D03*") and "P" in attributes and attributes["N"] != "N/C":
                reference, pin = attributes["P"].split(",")[:2]
                pads.add((reference, pin, attributes["N"]))
    return pads


def test_every_ic_type_has_a_pinout(boards: dict[str, RawNetlist]) -> None:
    """Make sure that no IC escapes the checks of this file.

    Args:
        boards: Unmodified boards.
    """
    kinds = {kind for board in boards.values() for kind, _ in board.components.values()}
    ics = {kind for kind in kinds if kind.startswith(("74", "28"))}
    assert {kind for kind in ics if kind[4:] not in PINOUTS and kind not in PINOUTS} == set()


@pytest.mark.parametrize("board", BOARDS)
def test_every_ic_is_powered(pins: list[Pin], board: str) -> None:
    """Check the supply and ground pin of each IC.

    Args:
        pins: Pins of all ICs.
        board: Module prefix.
    """
    supplies = [pin for pin in pins if pin.board == board and pin.supply is not None]
    assert supplies
    assert [p.name for p in supplies if p.wire is None or p.wire.supply is not p.supply] == []


@pytest.mark.parametrize("board", BOARDS)
def test_board_takes_its_supply_from_the_backplane(
    boards: dict[str, RawNetlist], slots: dict[str, dict[str, str]], board: str
) -> None:
    """Compare all supply contacts of the edge connector with the backplane slot.

    Args:
        boards: Unmodified boards.
        slots: Nets of the backplane slots.
        board: Module prefix.
    """
    supplies = {pin: nets["MOD1"] for pin, nets in slots.items() if nets["MOD1"] in SUPPLIES}
    contacts = {
        pin: net
        for reference, pin, net in iterate_terminals(boards[board])
        if boards[board].components[reference][0] == "BusConnector"
        and (net in SUPPLIES or pin in supplies)
    }
    open_grounds = OPEN_GROUNDS.get(board, set())
    assert contacts == {pin: net for pin, net in supplies.items() if pin not in open_grounds}


def test_external_header_is_grounded(boards: dict[str, RawNetlist]) -> None:
    """Check the ground pins of the header, and that no other pin carries a supply.

    Args:
        boards: Unmodified boards.
    """
    supplies = {
        (pin, net)
        for reference, pin, net in iterate_terminals(boards["I"])
        if reference == "PAD2" and net in SUPPLIES
    }
    assert supplies == {(pin, "GND") for pin in HEADER_GROUNDS}


@pytest.mark.parametrize("board", mark_boards(C1="BUG-007"))
def test_no_output_is_tied_to_a_supply(pins: list[Pin], board: str) -> None:
    """Look for outputs that are shorted to VCC or GND.

    Args:
        pins: Pins of all ICs.
        board: Module prefix.
    """
    outputs = [pin for pin in pins if pin.board == board and pin.is_output and pin.wire]
    assert [pin.name for pin in outputs if pin.wire and pin.wire.supply is not None] == []


@pytest.mark.parametrize("board", mark_boards(C1="BUG-007", I="BUG-004"))
def test_no_outputs_drive_a_net_at_the_same_time(pins: list[Pin], board: str) -> None:
    """Look for nets where an output meets another one that is never released for it.

    Three-state outputs conflict when one line enables both. An output that always drives
    conflicts with every other output, also on another board.

    Args:
        pins: Pins of all ICs.
        board: Module prefix of the board with one of the outputs.
    """
    outputs = [pin for pin in pins if pin.is_output and pin.wire and pin.wire.supply is None]
    conflicts = [
        (left.name, right.name)
        for left in outputs
        for right in outputs
        if left.board == board
        and left.name != right.name
        and left.wire is right.wire
        and (left.enable is right.enable or None in (left.enable, right.enable))
    ]
    assert conflicts == []


@pytest.mark.parametrize("board", mark_boards(C1="BUG-007", PC="BUG-017"))
def test_every_used_input_has_a_driver(
    pins: list[Pin], driven_wires: dict[Wire, set[str]], board: str
) -> None:
    """Look for floating inputs, also through the backplane.

    The unused flip-flop of U3 on core_1 is excluded. Its clear input is grounded and nothing
    reads its outputs, which test_unused_flip_flop_cannot_affect_the_board checks.

    Args:
        pins: Pins of all ICs.
        driven_wires: Drivers by node.
        board: Module prefix.
    """
    inputs = [pin for pin in pins if pin.board == board and pin.is_input]
    floating = {
        pin.name for pin in inputs if pin.wire is None or not driven_wires[pin.wire] - {pin.name}
    }
    assert floating - UNUSED_FLIP_FLOP == set()


def test_unused_flip_flop_cannot_affect_the_board(pins: list[Pin]) -> None:
    """Check the conditions that allow open inputs on the second half of U3 on core_1.

    Args:
        pins: Pins of all ICs.
    """
    wires = {pin.name: pin.wire for pin in pins}
    clear = wires["C1:U3.15"]
    assert clear is not None and clear.supply is False
    assert (wires["C1:U3.9"], wires["C1:U3.10"]) == (None, None)


def test_every_backplane_signal_has_a_driver(
    circuit: Circuit, driven_wires: dict[Wire, set[str]], slots: dict[str, dict[str, str]]
) -> None:
    """Check all named backplane lines, whether or not a board uses them.

    Args:
        circuit: Boards joined by the backplane.
        driven_wires: Drivers by node.
        slots: Nets of the backplane slots.
    """
    undriven = [pin for pin in slots if not driven_wires.get(circuit.pads.get(f"BP.{pin}"))]
    assert undriven == []


def test_backplane_connects_the_same_pins_of_all_slots(slots: dict[str, dict[str, str]]) -> None:
    """Check that each signal joins one pin number in all eight slots.

    Args:
        slots: Nets of the backplane slots.
    """
    signals = [nets["MOD1"] for nets in slots.values() if nets["MOD1"] not in ("VCC", "GND")]
    assert len(set(signals)) == len(signals)
    assert {pin: n for pin, n in slots.items() if n != dict.fromkeys(SLOTS, n["MOD1"])} == {}


@pytest.mark.parametrize("board", BOARDS)
def test_board_uses_the_backplane_signal_names(
    boards: dict[str, RawNetlist], slots: dict[str, dict[str, str]], board: str
) -> None:
    """Compare the signal on each connector pin with the backplane, apart from its polarity mark.

    Args:
        boards: Unmodified boards.
        slots: Nets of the backplane slots.
        board: Module prefix.
    """
    netlist = boards[board]
    labels = {
        pin: net
        for reference, pin, net in iterate_terminals(netlist)
        if netlist.components[reference][0] == "BusConnector" and not net.startswith("unconnected-")
    }
    assert labels
    mismatches = {
        pin: (net, slots.get(pin))
        for pin, net in labels.items()
        if pin not in slots or normalize_label(net) != normalize_label(slots[pin]["MOD1"])
    }
    assert mismatches == {}


@pytest.mark.target("pcb")
@pytest.mark.parametrize("directory", GERBERS)
def test_gerbers_match_the_layout(directory: str) -> None:
    """Compare the fabricated pad nets with the present layout.

    Args:
        directory: Directory name below gerbers.
    """
    layout = read_layout(GERBERS[directory].with_suffix(".kicad_pcb"))
    fabricated = read_gerber_pads(ROOT / "gerbers" / directory)
    assert fabricated
    assert fabricated ^ set(iterate_terminals(layout)) == set()
