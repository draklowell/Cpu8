import re
from collections.abc import Iterator
from pathlib import Path

from simulator.engine.cadstar import RawNetlist, parse_raw

ROOT = Path(__file__).resolve().parents[1]
SCHEMATICS = ROOT / "schematics"
BOARDS = {
    "ALU": ("alu_hub", SCHEMATICS / "alu_hub" / "alu_hub"),
    "C1": ("core_1", SCHEMATICS / "core_1" / "core_1"),
    "C2": ("core_2", SCHEMATICS / "core_2" / "core_2"),
    "C3": ("core_3", SCHEMATICS / "core_3" / "core_3"),
    "I": ("interface", SCHEMATICS / "interface" / "interface"),
    "PC": ("program_counter", SCHEMATICS / "program_counter" / "pc"),
    "REG": ("register_file_accum", SCHEMATICS / "register_file_accum" / "register_file_accum"),
    "SP": ("stack_pointer", SCHEMATICS / "stack_pointer" / "step_counter"),
}
FOOTPRINT = re.compile(r'^\t\(footprint "([^"]*)"$.*?^\t\)$', re.MULTILINE | re.DOTALL)
PROPERTY = re.compile(r'^\t\t\(property "(Reference|Value)" "([^"]*)"', re.MULTILINE)
PAD = re.compile(r'^\t\t\(pad "([^"]+)" .*?^\t\t\)$', re.MULTILINE | re.DOTALL)
PAD_NET = re.compile(r'\(net \d+ "([^"]*)"\)')


def read_layout(path: Path) -> RawNetlist:
    """Read the connectivity that a KiCad layout assigns to its pads.

    Args:
        path: Layout file in the KiCad 9 format.

    Returns:
        Components and nets in the same form as a CADSTAR export.
    """
    components: dict[str, tuple[str, str]] = {}
    nets: dict[str, list[tuple[str, str]]] = {}
    for footprint in FOOTPRINT.finditer(path.read_text()):
        properties = dict(PROPERTY.findall(footprint[0]))
        reference = properties["Reference"]
        components[reference] = (properties["Value"], footprint[1])
        for pad in PAD.finditer(footprint[0]):
            for net in PAD_NET.findall(pad[0]):
                terminal = (reference, pad[1])
                if terminal not in nets.setdefault(net, []):
                    nets[net].append(terminal)
    return RawNetlist(components, nets)


def read_boards(target: str, exports: Path) -> dict[str, RawNetlist]:
    """Read every CPU board from the schematic exports or from the layouts.

    Args:
        target: Either "schematic" or "pcb".
        exports: Directory with CADSTAR exports, used for schematics.

    Returns:
        Raw netlists keyed by the simulator module prefix.
    """
    if target == "pcb":
        return {
            name: read_layout(source.with_suffix(".kicad_pcb"))
            for name, (_, source) in BOARDS.items()
        }
    return {
        name: parse_raw((exports / f"{stem}.frp").read_text()) for name, (stem, _) in BOARDS.items()
    }


def iterate_terminals(netlist: RawNetlist) -> Iterator[tuple[str, str, str]]:
    """Walk through every connected pin of a board.

    Args:
        netlist: Raw board connectivity.

    Yields:
        Component reference, pin number and net name.
    """
    for net, terminals in netlist.nets.items():
        for reference, pin in terminals:
            yield reference, pin, net
