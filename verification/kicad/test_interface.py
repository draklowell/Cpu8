import pytest
from simulator.engine.cadstar import RawNetlist

from verification.circuit import Circuit

BUS = tuple(f"BP.A{pin}" for pin in range(51, 59))
EXTERNAL = tuple(f"PAD2.{pin}" for pin in range(4, 12))
ADDRESS = tuple(f"PAD2.{pin}" for pin in range(22, 38))
NOT_CLOCK = "BP.B73"
PULSE = "BP.B74"
RESET = "BP.A69"
NOT_WRITE = "BP.A14"
NOT_READ = "BP.B14"
NOT_ACKNOWLEDGE = "BP.B31"
LOAD_HIGH = "BP.A30"
LOAD_LOW = "BP.A31"
DECREMENT = "BP.B60"
INCREMENT = "BP.B61"
PATTERNS = (0x00, 0xFF, 0x55, 0xAA, *(1 << i for i in range(8)), *(0xFF ^ 1 << i for i in range(8)))
BYTE_BORDERS = [
    (0x3500, 0x35FF),
    (0x35FF, 0x3500),
    (0x350F, 0x3510),
    (0x3510, 0x350F),
    (0x0035, 0xFF35),
    (0xFF35, 0x0035),
    (0x0F35, 0x1035),
    (0x1035, 0x0F35),
]
TRANSFERS = {
    "read": (NOT_READ, EXTERNAL, BUS),
    "acknowledge": (NOT_ACKNOWLEDGE, EXTERNAL, BUS),
    "write": (NOT_WRITE, BUS, EXTERNAL),
}
SHORTED_BITS = {("read", 5), ("read", 6), ("acknowledge", 5), ("acknowledge", 6), ("write", 6)}
DIRECTIONS = [
    pytest.param(INCREMENT, 1, (0x0000, 0x00F8, 0x0FF8, 0x7FF8, 0xFFF8), id="up"),
    pytest.param(DECREMENT, -1, (0x0007, 0x0107, 0x1007, 0x8007, 0xFFFF), id="down"),
]


def drive_word(circuit: Circuit, pads: tuple[str, ...], value: int | None) -> None:
    """Drive a group of pins, or release it.

    Args:
        circuit: Board under test.
        pads: Pins from the least significant bit.
        value: Number to drive, or None to release the pins.
    """
    for i, pad in enumerate(pads):
        circuit.drive(pad, None if value is None else bool(value >> i & 1))
    circuit.settle()


def drive_levels(circuit: Circuit, *levels: tuple[str, bool]) -> None:
    """Change pins one after another and let the board settle after each change.

    Args:
        circuit: Board under test.
        levels: Pins with their new levels.
    """
    for pad, level in levels:
        circuit.drive(pad, level)
        circuit.settle()


def run_clock(circuit: Circuit, has_pulse: bool = True) -> None:
    """Run the low phase, the rising edge and the pulse that follows it.

    Args:
        circuit: Board under test, with CLK high.
        has_pulse: Whether PULSE is generated.
    """
    drive_levels(circuit, (NOT_CLOCK, True), (NOT_CLOCK, False), (PULSE, has_pulse), (PULSE, False))


def load_byte(circuit: Circuit, enable: str, value: int) -> None:
    """Load one byte of the address register from the internal bus.

    Args:
        circuit: Board under test.
        enable: Load enable of the byte.
        value: Byte to load.
    """
    drive_levels(circuit, (enable, True))
    drive_word(circuit, BUS, value)
    run_clock(circuit)
    drive_levels(circuit, (enable, False))
    drive_word(circuit, BUS, None)


def load_address(circuit: Circuit, value: int) -> None:
    """Load both bytes of the address register, starting with the high byte.

    Args:
        circuit: Board under test.
        value: Address to load.
    """
    load_byte(circuit, LOAD_HIGH, value >> 8)
    load_byte(circuit, LOAD_LOW, value & 0xFF)


def read_address(circuit: Circuit) -> int | None:
    """Sample the external address pins.

    Args:
        circuit: Board under test.

    Returns:
        The address, or None when a bit is undriven.
    """
    levels = [circuit.read(pad) for pad in ADDRESS]
    return None if None in levels else sum(bool(level) << i for i, level in enumerate(levels))


@pytest.fixture
def interface(boards: dict[str, RawNetlist]) -> Circuit:
    """Reset the unmodified interface board.

    Args:
        boards: Raw netlists of the design.

    Returns:
        The board with CLK high and inactive controls.
    """
    circuit = Circuit({"I": boards["I"]})
    for pad in (NOT_READ, NOT_WRITE, NOT_ACKNOWLEDGE, RESET):
        circuit.drive(pad, True)
    for pad in (LOAD_HIGH, LOAD_LOW, INCREMENT, DECREMENT, PULSE, NOT_CLOCK):
        circuit.drive(pad, False)
    circuit.settle()
    drive_levels(circuit, (RESET, False))
    return circuit


@pytest.mark.parametrize(
    ("transfer", "bit"),
    [
        pytest.param(
            transfer,
            bit,
            marks=[pytest.mark.bug("BUG-004")] if (transfer, bit) in SHORTED_BITS else [],
        )
        for transfer in TRANSFERS
        for bit in range(8)
    ],
)
def test_data_bit_passes_independently(interface: Circuit, transfer: str, bit: int) -> None:
    """Follow one data line through the transceiver while the other lines change.

    Args:
        interface: Board under test.
        transfer: Key of the bus operation in TRANSFERS.
        bit: Data line to check.
    """
    enable, source, destination = TRANSFERS[transfer]
    drive_levels(interface, (enable, False))
    observed = []
    for value in PATTERNS:
        drive_word(interface, source, value)
        observed.append(interface.read(destination[bit]))
    assert observed == [bool(value >> bit & 1) for value in PATTERNS]


@pytest.mark.parametrize(
    "transfer",
    [
        pytest.param("read", marks=pytest.mark.bug("BUG-004")),
        pytest.param("acknowledge", marks=pytest.mark.bug("BUG-004")),
        "write",
    ],
)
def test_transfer_has_one_driver_per_line(interface: Circuit, transfer: str) -> None:
    """Look for outputs that work against each other on any pattern.

    Args:
        interface: Board under test.
        transfer: Key of the bus operation in TRANSFERS.
    """
    enable, source, _ = TRANSFERS[transfer]
    drive_levels(interface, (enable, False))
    contentions = {}
    for value in PATTERNS:
        drive_word(interface, source, value)
        contentions |= interface.contentions()
    assert contentions == {}


@pytest.mark.parametrize(
    ("source", "destination"), [(EXTERNAL, BUS), (BUS, EXTERNAL)], ids=["inward", "outward"]
)
def test_idle_transceiver_isolates_the_buses(
    interface: Circuit, source: tuple[str, ...], destination: tuple[str, ...]
) -> None:
    """Drive one side without a bus operation and expect the other side to float.

    Args:
        interface: Board under test.
        source: Driven pins.
        destination: Pins on the other side.
    """
    observed = set()
    for value in PATTERNS:
        drive_word(interface, source, value)
        observed |= {interface.read(pad) for pad in destination}
    assert observed == {None}


@pytest.mark.parametrize("transfer", TRANSFERS)
def test_transceiver_releases_the_bus_after_a_transfer(interface: Circuit, transfer: str) -> None:
    """End a transfer while the source is still driven.

    Args:
        interface: Board under test.
        transfer: Key of the bus operation in TRANSFERS.
    """
    enable, source, destination = TRANSFERS[transfer]
    drive_word(interface, source, 0xFF)
    drive_levels(interface, (enable, False), (enable, True))
    assert [interface.read(pad) for pad in destination] == [None] * 8


def test_address_loads_both_bytes(interface: Circuit) -> None:
    """Load a different bit pattern into each byte and sample the address pins.

    Args:
        interface: Simulated interface board.
    """
    expected = [value << 8 | value ^ 0x3C for value in PATTERNS]
    observed = []
    for value in expected:
        load_address(interface, value)
        observed.append(read_address(interface))
    assert observed == expected


@pytest.mark.parametrize(
    ("enable", "loaded"), [(LOAD_HIGH, 0xA55A), (LOAD_LOW, 0x5AA5)], ids=["high", "low"]
)
def test_address_loads_only_during_the_pulse(interface: Circuit, enable: str, loaded: int) -> None:
    """Change the bus before, during and after the pulse of an enabled load.

    Args:
        interface: Board under test.
        enable: Load enable of one byte.
        loaded: Expected address after 0xA5 was loaded into one byte of 0x5A5A.
    """
    load_address(interface, 0x5A5A)
    drive_levels(interface, (enable, True))
    drive_word(interface, BUS, 0x3C)
    run_clock(interface, has_pulse=False)
    observed = [read_address(interface)]
    drive_word(interface, BUS, 0xA5)
    drive_levels(interface, (PULSE, True), (PULSE, False))
    drive_word(interface, BUS, 0xC3)
    run_clock(interface, has_pulse=False)
    observed.append(read_address(interface))
    assert observed == [0x5A5A, loaded]


def test_address_holds_without_an_enable(interface: Circuit) -> None:
    """Clock and pulse the board with a changing bus and inactive controls.

    Args:
        interface: Simulated interface board.
    """
    load_address(interface, 0x5AC3)
    for value in PATTERNS:
        drive_word(interface, BUS, value)
        run_clock(interface)
    assert read_address(interface) == 0x5AC3


def test_address_load_does_not_count(interface: Circuit) -> None:
    """Load one byte across borders where a stray carry or borrow would change the other.

    Args:
        interface: Simulated interface board.
    """
    observed = []
    for start, end in BYTE_BORDERS:
        load_address(interface, start)
        if start >> 8 == end >> 8:
            load_byte(interface, LOAD_LOW, end & 0xFF)
        else:
            load_byte(interface, LOAD_HIGH, end >> 8)
        observed.append((start, read_address(interface)))
    assert observed == BYTE_BORDERS


@pytest.mark.parametrize(("control", "step", "starts"), DIRECTIONS)
def test_address_count_crosses_every_nibble_border(
    interface: Circuit, control: str, step: int, starts: tuple[int, ...]
) -> None:
    """Count 16 clocks from values just before each carry or borrow and before the wraparound.

    Args:
        interface: Board under test.
        control: Count enable.
        step: Change per clock.
        starts: Addresses to start from.
    """
    observed = []
    for start in starts:
        load_address(interface, start)
        drive_levels(interface, (control, True))
        for _ in range(16):
            run_clock(interface)
            observed.append(read_address(interface))
        drive_levels(interface, (control, False))
    assert observed == [start + step * i & 0xFFFF for start in starts for i in range(1, 17)]


@pytest.mark.parametrize(("control", "step"), [(INCREMENT, 1), (DECREMENT, -1)], ids=["up", "down"])
def test_address_changes_once_at_the_rising_edge(
    interface: Circuit, control: str, step: int
) -> None:
    """Sample the address in every phase of one enabled clock and after an idle clock.

    Args:
        interface: Board under test.
        control: Count enable.
        step: Change per clock.
    """
    load_address(interface, 0x5AC3)
    observed = []
    for pad, level in (
        (control, True),
        (NOT_CLOCK, True),
        (NOT_CLOCK, False),
        (control, False),
    ):
        drive_levels(interface, (pad, level))
        observed.append(read_address(interface))
    run_clock(interface)
    observed.append(read_address(interface))
    assert observed == [0x5AC3, 0x5AC3, *[0x5AC3 + step] * 3]


@pytest.mark.parametrize(
    "control",
    [LOAD_HIGH, LOAD_LOW, INCREMENT, DECREMENT],
    ids=["load_high", "load_low", "increment", "decrement"],
)
def test_reset_overrides_address_loads_and_counts(interface: Circuit, control: str) -> None:
    """Reset without a clock, then clock an active control before and after the release.

    Args:
        interface: Board under test.
        control: Active control.
    """
    load_address(interface, 0xFFFF)
    drive_levels(interface, (RESET, True))
    observed = [read_address(interface)]
    drive_levels(interface, (control, True))
    drive_word(interface, BUS, 0xFF)
    run_clock(interface)
    drive_levels(interface, (control, False), (RESET, False))
    run_clock(interface)
    observed.append(read_address(interface))
    assert observed == [0x0000, 0x0000]
