import pytest
from simulator.engine.entities.base import Network, NetworkState
from simulator.engine.entities.ics.ic74373 import IC74373
from simulator.engine.parser import parse

DATASHEET_PINOUT = {
    "1": "N_OE",
    "2": "Q0",
    "3": "D0",
    "4": "D1",
    "5": "Q1",
    "6": "Q2",
    "7": "D2",
    "8": "D3",
    "9": "Q3",
    "10": "GND",
    "11": "LE",
    "12": "Q4",
    "13": "D4",
    "14": "D5",
    "15": "Q5",
    "16": "Q6",
    "17": "D6",
    "18": "D7",
    "19": "Q7",
    "20": "VCC",
}


@pytest.fixture
def latch() -> IC74373:
    return IC74373("U1", {pin: Network(pin) for pin in DATASHEET_PINOUT})


def apply_inputs(
    latch: IC74373,
    data: int,
    is_latch_enabled: bool,
    is_output_disabled: bool,
    is_powered: bool = True,
) -> list[NetworkState]:
    levels = {
        latch.VCC: is_powered,
        latch.GND: False,
        latch.LE: is_latch_enabled,
        latch.N_OE: is_output_disabled,
    } | {pin: bool(data >> i & 1) for i, pin in enumerate(latch.D)}
    for pin, is_high in levels.items():
        latch.pins[pin].set("TEST", is_high)
        latch.pins[pin].propagate()
    latch.propagate()
    for pin in latch.Q:
        latch.pins[pin].propagate()
    return [latch.pins[pin].state for pin in latch.Q]


def expect_byte(value: int) -> list[NetworkState]:
    return [
        NetworkState.DRIVEN_HIGH if value >> i & 1 else NetworkState.DRIVEN_LOW for i in range(8)
    ]


HIGH_IMPEDANCE = [NetworkState.FLOATING] * 8


def test_pinout_matches_datasheet(latch: IC74373) -> None:
    assert dict(latch.get_pin_aliases()) == DATASHEET_PINOUT


@pytest.mark.parametrize("data", [0x00, 0xFF, *(1 << i for i in range(8))])
def test_outputs_follow_data_while_enabled(latch: IC74373, data: int) -> None:
    apply_inputs(latch, data ^ 0xFF, is_latch_enabled=True, is_output_disabled=False)

    outputs = apply_inputs(latch, data, is_latch_enabled=True, is_output_disabled=False)

    assert outputs == expect_byte(data)


def test_outputs_hold_data_while_latched(latch: IC74373) -> None:
    apply_inputs(latch, 0xA6, is_latch_enabled=True, is_output_disabled=False)

    outputs = apply_inputs(latch, 0x59, is_latch_enabled=False, is_output_disabled=False)

    assert outputs == expect_byte(0xA6)


def test_output_control_does_not_affect_latches(latch: IC74373) -> None:
    apply_inputs(latch, 0xA6, is_latch_enabled=True, is_output_disabled=False)

    assert apply_inputs(latch, 0x59, False, True) == HIGH_IMPEDANCE
    assert apply_inputs(latch, 0x59, False, False) == expect_byte(0xA6)
    assert apply_inputs(latch, 0x3C, True, True) == HIGH_IMPEDANCE
    assert apply_inputs(latch, 0x59, False, False) == expect_byte(0x3C)


def test_unpowered_latch_releases_outputs(latch: IC74373) -> None:
    outputs = apply_inputs(
        latch, 0xFF, is_latch_enabled=True, is_output_disabled=False, is_powered=False
    )

    assert outputs == HIGH_IMPEDANCE
    assert latch.get_variables() == {"Q": 0}


def test_variable_access(latch: IC74373) -> None:
    assert latch.set_variable("Q", 0x1A5)
    assert latch.get_variables() == {"Q": 0xA5}
    assert not latch.set_variable("LE", 1)


def test_parser_loads_74ls373() -> None:
    components, _ = parse(
        '.ADD_COM U5 "74LS373" "Package_DIP:DIP-20_W7.62mm"\n.ADD_TER U5 11 "LE"\n'
    )

    assert [type(component) for component in components] == [IC74373]
