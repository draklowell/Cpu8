import xml.etree.ElementTree as ElementTree

import pytest

from dragonfly import ROOT

REGISTER_INPUT = "(430,570)"
FLAG_SPLITTER_LOW_INPUT = "(310,480)"
UPDATE_PIN = "(230,670)"
CONSTANT_BUFFER = "(280,530)"
CONSTANT_BUFFER_INPUT = "(280,550)"
CONSTANT_BUFFER_ENABLE = "(290,540)"


@pytest.fixture(scope="module")
def flag_register() -> ElementTree.Element:
    """Load the flag register circuit of the Logisim CPU model."""
    circuits = ElementTree.parse(ROOT / "logisim" / "main.circ").getroot()
    return next(circuits.iterfind("circuit[@name='FlagRegister']"))


def trace_net(circuit: ElementTree.Element, start: str) -> set[str]:
    """Collect all wire ends that are connected to a location.

    Args:
        circuit: Logisim circuit element.
        start: Location to start from, in the format of the circuit file.

    Returns:
        Locations on the same net, including the start.
    """
    net = {start}
    pending = [start]
    while pending:
        location = pending.pop()
        for wire in circuit.iterfind("wire"):
            ends = {wire.attrib["from"], wire.attrib["to"]}
            if location in ends:
                pending += ends - net
                net |= ends
    return net


def test_constant_is_not_connected_to_register_input(flag_register: ElementTree.Element) -> None:
    """Check that no constant drives the register input or the flag splitter directly."""
    constants = {
        component.attrib["loc"] for component in flag_register.iterfind("comp[@name='Constant']")
    }
    assert constants
    for location in (REGISTER_INPUT, FLAG_SPLITTER_LOW_INPUT):
        assert not constants & trace_net(flag_register, location)


def test_constant_buffer_is_enabled_by_update(flag_register: ElementTree.Element) -> None:
    """Check that the constant reaches the flag splitter only while the ALU updates the flags."""
    buffers = {
        component.attrib["loc"]
        for component in flag_register.iterfind("comp[@name='Controlled Buffer']")
    }
    constant = next(flag_register.iterfind("comp[@name='Constant']")).attrib["loc"]
    assert CONSTANT_BUFFER in buffers
    assert CONSTANT_BUFFER in trace_net(flag_register, FLAG_SPLITTER_LOW_INPUT)
    assert constant in trace_net(flag_register, CONSTANT_BUFFER_INPUT)
    assert UPDATE_PIN in trace_net(flag_register, CONSTANT_BUFFER_ENABLE)
