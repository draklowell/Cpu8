from simulator.engine.cadstar import Components, Nets, RawNetlist, parse_raw
from simulator.engine.entities.base import Component, Network
from simulator.engine.entities.busconnector import BusConnector
from simulator.engine.entities.ics.ic28c256 import IC28C256
from simulator.engine.entities.ics.ic74xx import IC7400, IC7402, IC7404, IC74109
from simulator.engine.entities.ics.ic74138 import IC74138
from simulator.engine.entities.ics.ic74154 import IC74154
from simulator.engine.entities.ics.ic74161 import IC74161
from simulator.engine.entities.ics.ic74181 import IC74181
from simulator.engine.entities.ics.ic74193 import IC74193
from simulator.engine.entities.ics.ic74245 import IC74245
from simulator.engine.entities.ics.ic74273 import IC74273
from simulator.engine.entities.ics.ic74373 import IC74373
from simulator.engine.entities.ics.ic74573 import IC74573
from simulator.engine.entities.ics.ic74574 import IC74574
from simulator.engine.entities.interface import Interface

FOOTPRINTS_FILTERED_OUT = {
    "TestPoint:TestPoint_Pad_D1.0mm",
}

NAMES_FILTERED_OUT = {"C"}
NAMES_RESISTOR = {"R", "5kOhm"}

MAPPING = {
    "74LS00": IC7400,
    "74LS02": IC7402,
    "74LS04": IC7404,
    "74LS109": IC74109,
    "74LS138": IC74138,
    "74LS154": IC74154,
    "74LS161": IC74161,
    "74LS181": IC74181,
    "74LS193": IC74193,
    "74LS245": IC74245,
    "74LS273": IC74273,
    "74LS373": IC74373,
    "74LS573": IC74573,
    "74LS574": IC74574,
    "74HC00": IC7400,
    "74HC02": IC7402,
    "74HC04": IC7404,
    "74HC109": IC74109,
    "74HC138": IC74138,
    "74HC154": IC74154,
    "74HC161": IC74161,
    "74HC181": IC74181,
    "74HC193": IC74193,
    "74HC245": IC74245,
    "74HC273": IC74273,
    "74HC573": IC74573,
    "74HC574": IC74574,
    "28C256": IC28C256,
    "BusConnector": BusConnector,
    "Conn_02x19_Counter_Clockwise": Interface,
}


def _replace_resistors(components_data: Components, networks_data: Nets) -> RawNetlist:
    to_remove = []
    for uuid, (type_name, _) in components_data.items():
        if type_name not in NAMES_RESISTOR:
            continue

        to_remove.append(uuid)
        connected_nets = []
        new_net = []
        for net_name, terminals in networks_data.items():
            for component_uuid, pin in terminals:
                if component_uuid == uuid:
                    connected_nets.append(net_name)
                    break
            else:
                continue

            for component_uuid, pin in terminals:
                if component_uuid != uuid:
                    new_net.append((component_uuid, pin))

        if len(connected_nets) != 2:
            raise ValueError(f"Resistor {uuid} does not have exactly two connections")

        if connected_nets[0] == "VCC":
            networks_data["VCC"] = new_net
            del networks_data[connected_nets[1]]
        elif connected_nets[1] == "VCC":
            networks_data["VCC"] = new_net
            del networks_data[connected_nets[0]]
        else:
            raise ValueError(f"Resistor {uuid} is not connected to VCC")

    for uuid in to_remove:
        del components_data[uuid]

    return RawNetlist(components_data, networks_data)


def parse(data: str) -> tuple[list[Component], list[Network]]:
    components_data, networks_data = parse_raw(data)
    components_data, networks_data = _replace_resistors(components_data, networks_data)

    pinouts: dict[str, dict[str, Network]] = {}

    components = []
    networks = []

    for name, terminals in networks_data.items():
        network = Network(name)
        networks.append(network)
        for component_name, pin in terminals:
            if component_name not in pinouts:
                pinouts[component_name] = {}

            pinouts[component_name][pin] = network

    for uuid, (type_name, footprint) in components_data.items():
        if footprint in FOOTPRINTS_FILTERED_OUT:
            continue

        if type_name in NAMES_FILTERED_OUT:
            continue

        if type_name not in MAPPING:
            raise ValueError(f"Unknown component type {type_name}")

        component_class = MAPPING[type_name]
        component = component_class(name=uuid, pins=pinouts.get(uuid, {}))
        components.append(component)

    return components, networks
