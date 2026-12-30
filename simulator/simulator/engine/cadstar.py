import re
from typing import NamedTuple

type Components = dict[str, tuple[str, str]]
type Nets = dict[str, list[tuple[str, str]]]


class RawNetlist(NamedTuple):
    """CADSTAR records before simulator transformations.

    Attributes:
        components: References mapped to the original value and footprint.
        nets: Net names mapped to component and pin pairs in file order.
    """

    components: Components
    nets: Nets


def parse_raw(data: str) -> RawNetlist:
    """Read component and terminal records from a KiCad CADSTAR export.

    Args:
        data: Netlist text including any indented terminal continuations.

    Returns:
        The original components and nets in declaration order.
    """
    components: Components = {}
    networks: Nets = {}
    terminals: list[tuple[str, str]] | None = None
    for number, record in enumerate(data.splitlines(), 1):
        line = record.strip()
        if not line:
            continue
        directive = line.split(maxsplit=1)[0]
        if directive == ".ADD_COM":
            match = re.fullmatch(r'\.ADD_COM\s+(\S+)\s+"([^"]*)"\s+"([^"]*)"', line)
            if not match:
                raise ValueError(f"Line {number}: invalid .ADD_COM")
            reference, value, footprint = match.groups()
            if reference in components:
                raise ValueError(f"Line {number}: duplicate component {reference}")
            components[reference] = (value, footprint)
            continue
        if directive == ".ADD_TER":
            match = re.fullmatch(r'\.ADD_TER\s+(\S+)\s+(\S+)\s+"([^"]*)"', line)
            if not match:
                raise ValueError(f"Line {number}: invalid .ADD_TER")
            reference, pin, name = match.groups()
            if name in networks:
                raise ValueError(f"Line {number}: duplicate net {name}")
            terminals = []
            networks[name] = terminals
        elif directive == ".TER" or not line.startswith("."):
            fields = line.removeprefix(".TER").split()
            if len(fields) != 2:
                raise ValueError(f"Line {number}: invalid terminal continuation")
            reference, pin = fields
        else:
            continue

        if terminals is None:
            raise ValueError(f"Line {number}: terminal before .ADD_TER")
        if reference not in components:
            raise ValueError(f"Line {number}: undefined component {reference}")
        terminals.append((reference, pin))

    return RawNetlist(components, networks)
