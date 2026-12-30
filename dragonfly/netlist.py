from dataclasses import dataclass
from pathlib import Path

from dragonfly import ROOT
from simulator.export import MODULES
from simulator.simulator.engine.cadstar import RawNetlist, parse_raw


@dataclass(frozen=True)
class ModuleSource:
    """A module name, checkout-relative CADSTAR path and file availability."""

    module: str
    source: str
    available: bool


@dataclass(frozen=True)
class Terminal:
    """A component reference and its exact CADSTAR pin identifier."""

    component: str
    pin: str


@dataclass(frozen=True)
class Pin:
    """A listed pin, its original net and the other terminals on that net."""

    number: str
    net: str
    connections: list[Terminal]


@dataclass(frozen=True)
class Component:
    """A raw part declaration and the pins recorded for this part."""

    reference: str
    value: str
    footprint: str
    pins: list[Pin]


@dataclass(frozen=True)
class Module:
    """One board's raw CADSTAR connectivity and its source."""

    module: str
    source: str
    raw: RawNetlist

    def component(self, reference: str) -> Component:
        """Look up a component and its listed pins in file order.

        Args:
            reference: Exact component reference.

        Returns:
            The part and its recorded connections.
        """
        if reference not in self.raw.components:
            raise LookupError(f"Unknown component {reference!r} in {self.source}")
        value, footprint = self.raw.components[reference]
        pins = []
        for name, terminals in self.raw.nets.items():
            for component, number in terminals:
                if component == reference:
                    peers = [
                        Terminal(ref, pin)
                        for ref, pin in terminals
                        if (ref, pin) != (component, number)
                    ]
                    pins.append(Pin(number, name, peers))
        return Component(reference, value, footprint, pins)

    def pin(self, reference: str, number: str) -> Pin:
        """Find a recorded pin without inferring unlisted pins from the package.

        Args:
            reference: Exact component reference.
            number: Pin identifier, including any prefix or leading zeros.

        Returns:
            The pin, its net and the other terminals.
        """
        matches = [pin for pin in self.component(reference).pins if pin.number == number]
        if len(matches) > 1:
            raise ValueError(f"Multiple records for {reference}.{number} in {self.source}")
        if matches:
            return matches[0]
        raise LookupError(f"Unknown pin {reference}.{number} in {self.source}")

    def net(self, name: str) -> list[Terminal]:
        """List terminals on one net in source order.

        Args:
            name: Exact net name including punctuation.

        Returns:
            Terminals starting with the original .ADD_TER record.
        """
        if name not in self.raw.nets:
            raise LookupError(f"Unknown net {name!r} in {self.source}")
        return [Terminal(ref, pin) for ref, pin in self.raw.nets[name]]


def list_modules(root: Path = ROOT) -> list[ModuleSource]:
    """Discover exporter targets and additional local CADSTAR files.

    Args:
        root: Checkout containing the simulator directory.

    Returns:
        Modules ordered by exact file stem, including missing export targets.
    """
    paths = {Path("simulator") / output for _, output in MODULES}
    for directory in {path.parent for path in paths}:
        paths.update(
            path.relative_to(root) for path in (root / directory).glob("*.frp") if path.is_file()
        )
    return [
        ModuleSource(path.stem, path.as_posix(), (root / path).is_file()) for path in sorted(paths)
    ]


def inspect_module(module: str, root: Path = ROOT) -> Module:
    """Read a CADSTAR module without running the exporter or the simulator.

    Args:
        module: File stem from list_modules.
        root: Project checkout.

    Returns:
        Source information and raw connectivity before simulator transformations.
    """
    sources = {item.module: item for item in list_modules(root)}
    if module not in sources:
        raise LookupError(f"Unknown module {module!r}. See dragonfly inspect modules.")
    source = sources[module].source
    if not sources[module].available:
        raise FileNotFoundError(f"Missing netlist {source}")
    try:
        data = (root / source).read_text(encoding="utf-8")
        raw = parse_raw(data)
        if not raw.components:
            raise ValueError("No .ADD_COM records")
    except ValueError as error:
        raise ValueError(f"Malformed netlist {source}: {error}") from error
    return Module(module, source, raw)
