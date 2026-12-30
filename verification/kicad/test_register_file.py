import pytest
from simulator.engine.cadstar import RawNetlist

from verification.circuit import Circuit

DATA = tuple(f"BP.A{pin}" for pin in range(51, 59))
NOT_CLOCK = "BP.B73"
LOAD = {
    "ac": "BP.A21",
    "xh": "BP.A22",
    "yl": "BP.A24",
    "yh": "BP.A25",
    "zl": "BP.A26",
    "zh": "BP.A27",
}
READ = {
    "ac": "BP.B21",
    "xh": "BP.B22",
    "yl": "BP.B24",
    "yh": "BP.B25",
    "zl": "BP.B26",
    "zh": "BP.B27",
}
SHIFT_LEFT = "BP.B55"
SHIFT_RIGHT = "BP.B56"
PATTERNS = (0x00, 0xFF, 0x55, 0xAA, *(1 << i for i in range(8)), *(0xFF ^ 1 << i for i in range(8)))
CONTENTS = {"ac": 0x11, "xh": 0x22, "yl": 0x44, "yh": 0x88, "zl": 0x37, "zh": 0xC8}


def drive_levels(circuit: Circuit, *levels: tuple[str, bool]) -> None:
    """Change pins one after another and let the board settle after each change.

    Args:
        circuit: Board under test.
        levels: Pins with their new levels.
    """
    for pad, level in levels:
        circuit.drive(pad, level)
        circuit.settle()


def drive_data(circuit: Circuit, value: int | None) -> None:
    """Drive the data bus from outside the board, or release it.

    Args:
        circuit: Board under test.
        value: Byte to drive, or None to release the bus.
    """
    for i, pad in enumerate(DATA):
        circuit.drive(pad, None if value is None else bool(value >> i & 1))
    circuit.settle()


def sample_data(circuit: Circuit) -> int | None:
    """Read the present byte on the data bus.

    Args:
        circuit: Board under test.

    Returns:
        The byte, or None when a bit is undriven.
    """
    levels = [circuit.read(pad) for pad in DATA]
    return None if None in levels else sum(bool(level) << i for i, level in enumerate(levels))


def load_register(circuit: Circuit, name: str, value: int) -> None:
    """Load a register with an enable that is stable while CLK is high.

    Args:
        circuit: Board under test, with CLK low.
        name: Register to load.
        value: Byte to load.
    """
    drive_data(circuit, value)
    drive_levels(
        circuit, (LOAD[name], False), (NOT_CLOCK, False), (NOT_CLOCK, True), (LOAD[name], True)
    )
    drive_data(circuit, None)


def read_register(circuit: Circuit, name: str) -> int | None:
    """Select one register as the bus driver and sample the bus.

    Args:
        circuit: Board under test.
        name: Register to select.

    Returns:
        The byte, or None when a bit is undriven.
    """
    drive_levels(circuit, (READ[name], False))
    value = sample_data(circuit)
    drive_levels(circuit, (READ[name], True))
    return value


def read_registers(circuit: Circuit) -> dict[str, int | None]:
    """Read all registers.

    Args:
        circuit: Board under test.

    Returns:
        Register contents by name.
    """
    return {name: read_register(circuit, name) for name in READ}


@pytest.fixture
def registers(boards: dict[str, RawNetlist]) -> Circuit:
    """Power the unmodified register file and load a different byte into every register.

    Args:
        boards: Raw netlists of the design.

    Returns:
        The board with inactive controls and CLK low.
    """
    circuit = Circuit({"REG": boards["REG"]})
    for pad in (*LOAD.values(), *READ.values(), NOT_CLOCK):
        circuit.drive(pad, True)
    for pad in (SHIFT_LEFT, SHIFT_RIGHT):
        circuit.drive(pad, False)
    circuit.settle()
    for name, value in CONTENTS.items():
        load_register(circuit, name, value)
    return circuit


@pytest.mark.parametrize("name", LOAD)
def test_register_stores_every_bit(registers: Circuit, name: str) -> None:
    """Load bit patterns and read them back.

    Args:
        registers: Board under test.
        name: Register to check.
    """
    observed = []
    for value in PATTERNS:
        load_register(registers, name, value)
        observed.append(read_register(registers, name))
    assert observed == list(PATTERNS)


@pytest.mark.parametrize("name", LOAD)
def test_load_changes_only_the_enabled_register(registers: Circuit, name: str) -> None:
    """Load one register and compare all six.

    Args:
        registers: Board under test.
        name: Register to load.
    """
    load_register(registers, name, 0x5E)
    assert read_registers(registers) == CONTENTS | {name: 0x5E}


def test_registers_hold_without_an_enable(registers: Circuit) -> None:
    """Clock the board with a changing bus and no enable.

    Args:
        registers: Register names.
    """
    for value in PATTERNS:
        drive_data(registers, value)
        drive_levels(registers, (NOT_CLOCK, False), (NOT_CLOCK, True))
    drive_data(registers, None)
    assert read_registers(registers) == CONTENTS


@pytest.mark.parametrize("name", LOAD)
def test_register_loads_only_at_the_rising_edge(registers: Circuit, name: str) -> None:
    """Enable a register and change the bus before and after the rising edge of CLK.

    Args:
        registers: Board under test.
        name: Register to check.
    """
    drive_data(registers, 0xA5)
    drive_levels(registers, (LOAD[name], False))
    drive_data(registers, None)
    before = read_register(registers, name)
    drive_data(registers, 0x5E)
    drive_levels(registers, (NOT_CLOCK, False))
    drive_data(registers, 0xA1)
    drive_levels(registers, (NOT_CLOCK, True), (LOAD[name], True))
    drive_data(registers, None)
    assert (before, read_register(registers, name)) == (CONTENTS[name], 0x5E)


@pytest.mark.bug("BUG-006")
@pytest.mark.parametrize("name", LOAD)
def test_enable_during_high_clock_does_not_load(registers: Circuit, name: str) -> None:
    """Assert the enable while CLK is high, as the step after a rising edge does.

    Args:
        registers: Board under test.
        name: Register to check.
    """
    drive_levels(registers, (NOT_CLOCK, False))
    drive_data(registers, 0x5E)
    drive_levels(registers, (LOAD[name], False), (LOAD[name], True), (NOT_CLOCK, True))
    drive_data(registers, None)
    assert read_register(registers, name) == CONTENTS[name]


@pytest.mark.parametrize("name", READ)
def test_selected_register_drives_the_bus_alone(registers: Circuit, name: str) -> None:
    """Expect one driver on every line while a register is selected.

    Args:
        registers: Board under test.
        name: Register to select.
    """
    drive_levels(registers, (READ[name], False))
    assert sample_data(registers) == CONTENTS[name]
    assert registers.contentions() == {}


@pytest.mark.parametrize(
    "levels", [(False, False), (True, False), (False, True)], ids=["pass", "left", "right"]
)
def test_bus_is_released_when_no_register_is_selected(
    registers: Circuit, levels: tuple[bool, bool]
) -> None:
    """Expect an undriven bus, whatever the shift controls are.

    Args:
        registers: Board under test.
        levels: Levels of the left and right shift controls.
    """
    drive_levels(registers, (SHIFT_LEFT, levels[0]), (SHIFT_RIGHT, levels[1]))
    assert [registers.read(pad) for pad in DATA] == [None] * 8


@pytest.mark.parametrize(
    ("control", "expected"),
    [
        pytest.param(None, list(range(256)), id="pass"),
        pytest.param(SHIFT_LEFT, [value << 1 & 0xFF for value in range(256)], id="left"),
        pytest.param(SHIFT_RIGHT, [value >> 1 for value in range(256)], id="right"),
    ],
)
def test_accumulator_output_for_every_value(
    registers: Circuit, control: str | None, expected: list[int]
) -> None:
    """Read all accumulator values directly or shifted, with zeros shifted in.

    Args:
        registers: Board under test.
        control: Active shift control, or None.
        expected: Byte on the bus for each accumulator value.
    """
    observed = []
    for value in range(256):
        load_register(registers, "ac", value)
        if control:
            drive_levels(registers, (control, True))
        observed.append(read_register(registers, "ac"))
        if control:
            drive_levels(registers, (control, False))
    assert observed == expected
    assert read_registers(registers) == CONTENTS | {"ac": 0xFF}


@pytest.mark.parametrize(
    ("control", "expected"),
    [
        pytest.param(SHIFT_LEFT, [0x4A, 0x94, 0x28, 0x50, 0xA0, 0x40, 0x80, 0x00], id="left"),
        pytest.param(SHIFT_RIGHT, [0x52, 0x29, 0x14, 0x0A, 0x05, 0x02, 0x01, 0x00], id="right"),
    ],
)
def test_accumulator_loads_its_own_shifted_value(
    registers: Circuit, control: str, expected: list[int]
) -> None:
    """Shift the accumulator once per clock with a stable enable.

    Args:
        registers: Board under test.
        control: Active shift control.
        expected: Accumulator after each clock, starting from 0xA5.
    """
    load_register(registers, "ac", 0xA5)
    observed = []
    for _ in expected:
        drive_levels(
            registers,
            (control, True),
            (READ["ac"], False),
            (LOAD["ac"], False),
            (NOT_CLOCK, False),
            (NOT_CLOCK, True),
            (LOAD["ac"], True),
            (READ["ac"], True),
            (control, False),
        )
        observed.append(read_register(registers, "ac"))
    assert observed == expected
