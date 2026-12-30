from collections import defaultdict
from dataclasses import dataclass, field

from simulator.engine.cadstar import RawNetlist
from simulator.engine.entities.base import Component, Network
from simulator.engine.entities.ics.ic28c256 import IC28C256
from simulator.engine.parser import MAPPING, NAMES_RESISTOR

CONNECTORS = {"BusConnector", "Conn_02x19_Counter_Clockwise"}
QUIET_TICKS = 12
OSCILLATION_TICKS = 2000


@dataclass(eq=False)
class Wire:
    """Electrical node shared by one or more board nets.

    Attributes:
        names: Board-qualified net names joined in this node.
        level: Resolved logic level, or None when nothing drives the node.
        supply: Fixed level of a power rail, or None for a signal.
        is_pulled_up: Whether a resistor connects the node to VCC.
        drivers: Levels keyed by the driving pin.
        listeners: Devices with a pin on this node.
    """

    names: list[str] = field(default_factory=list)
    level: bool | None = None
    supply: bool | None = None
    is_pulled_up: bool = False
    drivers: dict[str, bool] = field(default_factory=dict)
    listeners: set[Device] = field(default_factory=set)

    @property
    def is_contended(self) -> bool:
        """Whether several outputs, or an output and a power rail, drive the node."""
        return len(self.drivers) > 1 or (self.supply is not None and bool(self.drivers))

    def resolve(self) -> bool | None:
        """Combine all drivers, where a low output wins as in TTL.

        Returns:
            The resulting level, or None when the node floats.
        """
        if self.supply is not None:
            return self.supply
        if self.drivers:
            return all(self.drivers.values())
        return True if self.is_pulled_up else None


class Terminal(Network):
    """Pin adapter that gives an IC model the interface of a simulator network.

    Args:
        circuit: Circuit that owns the pin.
        wire: Node connected to the pin.
        key: Board-qualified pin name.
    """

    def __init__(self, circuit: Circuit, wire: Wire, key: str) -> None:
        super().__init__(key)
        self.circuit = circuit
        self.wire = wire
        self.key = key

    def get(self) -> bool:
        """Read the logic level seen by the pin.

        Returns:
            The level of the node, using the floating level for undriven nodes.
        """
        level = self.wire.level
        return self.circuit.floating_level if level is None else level

    def is_floating(self) -> bool:
        """Check whether the node has no driver.

        Returns:
            True for an undriven node.
        """
        return self.wire.level is None

    def set(self, component: str, value: bool) -> None:
        """Record an output level for the current evaluation.

        Args:
            component: Name passed by the IC model. The pin already identifies the driver.
            value: Level to drive.
        """
        self.circuit.pending[self] = value


class Device:
    """One IC with its model and the outputs of its last evaluation.

    Args:
        model: IC model from the simulator.
    """

    def __init__(self, model: Component) -> None:
        self.model = model
        self.outputs: dict[Terminal, bool] = {}
        self.awake_until = 0


class Circuit:
    """Unit-delay simulation of one or more connected boards.

    The IC models are the ones used by the simulator. A device is evaluated only while its
    inputs or outputs have changed recently, which gives the same waveforms with less work.

    Args:
        boards: Raw netlists keyed by the module prefix.
        roms: Microcode images keyed by the ROM reference.
        floating_level: Level that inputs read from undriven nodes.
    """

    def __init__(
        self,
        boards: dict[str, RawNetlist],
        roms: dict[str, bytes] | None = None,
        floating_level: bool = False,
    ) -> None:
        self.floating_level = floating_level
        self.pending: dict[Terminal, bool] = {}
        self.wires: dict[str, Wire] = {}
        self.pads: dict[str, Wire] = {}
        self.devices: dict[str, Device] = {}
        self.tick_count = 0
        self.last_change = 0
        self._join_nets(boards)
        self._create_devices(boards, roms or {})
        self.awake = set(self.devices.values())
        for device in self.awake:
            device.awake_until = QUIET_TICKS
        for wire in self.unique_wires():
            wire.level = wire.resolve()

    def _join_nets(self, boards: dict[str, RawNetlist]) -> None:
        connector_wires: dict[str, Wire] = {}
        for board, (components, nets) in boards.items():
            for net, terminals in nets.items():
                if net.startswith("unconnected-"):
                    continue
                wire = Wire()
                if net in ("VCC", "GND"):
                    wire = connector_wires.setdefault(net, wire)
                    wire.supply = net == "VCC"
                shared = {
                    connector_wires[pin]
                    for reference, pin in terminals
                    if components[reference][0] == "BusConnector" and pin in connector_wires
                }
                for other in shared - {wire}:
                    wire = self._merge(wire, other, connector_wires)
                wire.names.append(f"{board}:{net}")
                self.wires[f"{board}:{net}"] = wire
                for reference, pin in terminals:
                    kind = components[reference][0]
                    if kind == "BusConnector":
                        connector_wires[pin] = wire
                    elif kind in NAMES_RESISTOR:
                        wire.is_pulled_up |= "VCC" in {
                            other
                            for other, peers in nets.items()
                            if any(peer == reference for peer, _ in peers)
                        }
        for pin, wire in connector_wires.items():
            self.pads[f"BP.{pin}"] = wire
        for board, (components, nets) in boards.items():
            for net, terminals in nets.items():
                for reference, pin in terminals:
                    if (
                        components[reference][0] in CONNECTORS - {"BusConnector"}
                        and f"{board}:{net}" in self.wires
                    ):
                        self.pads[f"{reference}.{pin}"] = self.wires[f"{board}:{net}"]

    def _merge(self, left: Wire, right: Wire, connector_wires: dict[str, Wire]) -> Wire:
        keep, drop = (left, right) if left.supply is not None else (right, left)
        keep.names += drop.names
        keep.is_pulled_up |= drop.is_pulled_up
        for index in (connector_wires, self.wires):
            for key, wire in index.items():
                if wire is drop:
                    index[key] = keep
        return keep

    def _create_devices(self, boards: dict[str, RawNetlist], roms: dict[str, bytes]) -> None:
        for board, (components, nets) in boards.items():
            pinouts: dict[str, dict[str, Network]] = defaultdict(dict)
            connected: dict[str, set[str]] = defaultdict(set)
            for net, terminals in nets.items():
                if net.startswith("unconnected-"):
                    continue
                for reference, pin in terminals:
                    wire = self.wires[f"{board}:{net}"]
                    pinouts[reference][pin] = Terminal(self, wire, f"{board}:{reference}.{pin}")
                    connected[reference].add(net)
            for reference, (kind, _) in components.items():
                if kind not in MAPPING or kind in CONNECTORS:
                    continue
                model = MAPPING[kind](f"{board}:{reference}", pinouts[reference])
                if isinstance(model, IC28C256) and reference in roms:
                    model.load_data(roms[reference])
                device = Device(model)
                self.devices[model.name] = device
                for net in connected[reference]:
                    self.wires[f"{board}:{net}"].listeners.add(device)

    def attach(self, model: Component, pads: dict[str, str]) -> None:
        """Connect an external device to connector pins.

        Args:
            model: Device model with empty pins.
            pads: Model pin names mapped to connector pins.
        """
        model.pins = {
            pin: Terminal(self, self.pads[pad], f"{model.name}.{pad}") for pin, pad in pads.items()
        }
        device = Device(model)
        device.awake_until = self.tick_count + QUIET_TICKS
        self.devices[model.name] = device
        self.awake.add(device)
        for pad in pads.values():
            self.pads[pad].listeners.add(device)

    def unique_wires(self) -> list[Wire]:
        """List every electrical node once.

        Returns:
            Nodes in netlist order.
        """
        return list(dict.fromkeys(self.wires.values()))

    def drive(self, pad: str, level: bool | None) -> None:
        """Drive a connector pin from outside, or release it.

        Args:
            pad: Backplane pin such as "BP.A51" or header pin such as "PAD2.4".
            level: Level to drive, or None to release the pin.
        """
        wire = self.pads[pad]
        if level is None:
            wire.drivers.pop(pad, None)
        else:
            wire.drivers[pad] = level
        self._update(wire)

    def read(self, pad: str) -> bool | None:
        """Read the level of a connector pin.

        Args:
            pad: Backplane or header pin.

        Returns:
            The level, or None when nothing drives the pin.
        """
        return self.pads[pad].level

    def _update(self, wire: Wire) -> None:
        level = wire.resolve()
        if level != wire.level:
            wire.level = level
            self.last_change = self.tick_count
            for device in wire.listeners:
                device.awake_until = self.tick_count + QUIET_TICKS
                self.awake.add(device)

    def tick(self) -> None:
        """Evaluate all active devices once and apply their outputs together."""
        self.tick_count += 1
        changed = set()
        for device in list(self.awake):
            if device.awake_until < self.tick_count:
                self.awake.discard(device)
                continue
            self.pending = {}
            device.model.propagate()
            if self.pending == device.outputs:
                continue
            for terminal in device.outputs.keys() - self.pending.keys():
                del terminal.wire.drivers[terminal.key]
                changed.add(terminal.wire)
            for terminal, value in self.pending.items():
                if device.outputs.get(terminal) != value:
                    terminal.wire.drivers[terminal.key] = value
                    changed.add(terminal.wire)
            device.outputs = self.pending
            device.awake_until = self.tick_count + QUIET_TICKS
        for wire in changed:
            self._update(wire)

    def settle(self) -> int:
        """Advance until no device is active.

        Returns:
            Number of ticks until the last level change.
        """
        start = self.tick_count
        while self.awake:
            self.tick()
            if self.tick_count - start > OSCILLATION_TICKS:
                raise RuntimeError("The circuit does not settle")
        return max(0, self.last_change - start)

    def contentions(self) -> dict[str, list[str]]:
        """Find nodes that several outputs drive at the same time.

        Returns:
            Driving pins keyed by the first net name of each node.
        """
        return {
            wire.names[0]: sorted(wire.drivers) for wire in self.unique_wires() if wire.is_contended
        }
