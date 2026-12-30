from dataclasses import dataclass

import pytest
from simulator.engine.cadstar import RawNetlist

from verification.circuit import Circuit

DATA = tuple(f"BP.A{pin}" for pin in range(51, 59))
NOT_CLOCK = "BP.B73"
PULSE = "BP.B74"
RESET = "BP.A69"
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
INCREMENT_STARTS = (0x0000, 0x00F8, 0x0FF8, 0x7FF8, 0xFFF8)
DECREMENT_STARTS = (0x0007, 0x0107, 0x1007, 0x8007, 0xFFFF)


@dataclass(frozen=True)
class Counter:
    """Backplane pins of one 16-bit counter board.

    Attributes:
        board: Module prefix.
        load_high: Active-high load enable of the high byte.
        load_low: Active-high load enable of the low byte.
        read_high: Active-low output enable of the high byte.
        read_low: Active-low output enable of the low byte.
        increment: Active-high count enable.
        decrement: Active-high count enable, or None when the board only counts up.
    """

    board: str
    load_high: str
    load_low: str
    read_high: str
    read_low: str
    increment: str
    decrement: str | None


COUNTERS = {
    "PC": Counter("PC", "BP.A17", "BP.A18", "BP.B17", "BP.B18", "BP.B47", None),
    "SP": Counter("SP", "BP.A15", "BP.A16", "BP.B15", "BP.B16", "BP.B54", "BP.B53"),
}
DIRECTIONS = [
    pytest.param("PC", "increment", 1, id="PC-up"),
    pytest.param("SP", "increment", 1, id="SP-up"),
    pytest.param("SP", "decrement", -1, id="SP-down"),
]


class CounterBench:
    """Unmodified counter board that receives the signal order of the CPU.

    The controls change while CLK is high, because the step counter advances at the rising edge.

    Args:
        netlist: Raw netlist of the board.
        pins: Backplane pins of the board.
    """

    def __init__(self, netlist: RawNetlist, pins: Counter) -> None:
        self.circuit = Circuit({pins.board: netlist})
        self.pins = pins
        for pad in (pins.load_high, pins.load_low, pins.increment, PULSE, NOT_CLOCK):
            self.circuit.drive(pad, False)
        if pins.decrement:
            self.circuit.drive(pins.decrement, False)
        for pad in (pins.read_high, pins.read_low, RESET):
            self.circuit.drive(pad, True)
        self.circuit.settle()
        self.drive(RESET, False)

    def drive(self, pad: str, level: bool) -> None:
        """Change one pin and wait until the board settles.

        Args:
            pad: Backplane pin.
            level: New level.
        """
        self.circuit.drive(pad, level)
        self.circuit.settle()

    def drive_data(self, value: int | None) -> None:
        """Drive the data bus from outside the board, or release it.

        Args:
            value: Byte to drive, or None to release the bus.
        """
        for i, pad in enumerate(DATA):
            self.circuit.drive(pad, None if value is None else bool(value >> i & 1))
        self.circuit.settle()

    def sample_data(self) -> int | None:
        """Read the present byte on the data bus.

        Returns:
            The byte, or None when a bit is undriven.
        """
        levels = [self.circuit.read(pad) for pad in DATA]
        return None if None in levels else sum(bool(level) << i for i, level in enumerate(levels))

    def run_clock(self, has_pulse: bool = True) -> None:
        """Run the low phase, the rising edge and the pulse that follows it.

        Args:
            has_pulse: Whether PULSE is generated.
        """
        self.drive(NOT_CLOCK, True)
        self.drive(NOT_CLOCK, False)
        self.drive(PULSE, has_pulse)
        self.drive(PULSE, False)

    def load_byte(self, enable: str, value: int) -> None:
        """Load one byte of the counter.

        Args:
            enable: Load enable of the byte.
            value: Byte to load.
        """
        self.drive(enable, True)
        self.drive_data(value)
        self.run_clock()
        self.drive(enable, False)
        self.drive_data(None)

    def load(self, value: int) -> None:
        """Load both bytes, starting with the high byte.

        Args:
            value: Word to load.
        """
        self.load_byte(self.pins.load_high, value >> 8)
        self.load_byte(self.pins.load_low, value & 0xFF)

    def read_byte(self, enable: str) -> int | None:
        """Sample one byte of the counter over the bus.

        Args:
            enable: Output enable of the byte.

        Returns:
            The byte, or None when a bit is undriven.
        """
        self.drive(enable, False)
        value = self.sample_data()
        self.drive(enable, True)
        return value

    def read(self) -> int | None:
        """Read the counter over the bus.

        Returns:
            The word, or None when a bit is undriven.
        """
        high = self.read_byte(self.pins.read_high)
        low = self.read_byte(self.pins.read_low)
        return None if high is None or low is None else high << 8 | low


@pytest.fixture
def bench(request: pytest.FixtureRequest, boards: dict[str, RawNetlist]) -> CounterBench:
    """Reset an unmodified counter board.

    Args:
        request: Request whose parameter is the key in COUNTERS.
        boards: Raw netlists of the design.

    Returns:
        The board with CLK high and inactive controls.
    """
    return CounterBench(boards[request.param], COUNTERS[request.param])


@pytest.mark.parametrize("bench", COUNTERS, indirect=True)
def test_both_bytes_load_and_read_back(bench: CounterBench) -> None:
    """Load a different bit pattern into each byte.

    Args:
        bench: Simulated board or circuit.
    """
    expected = [value << 8 | value ^ 0x3C for value in PATTERNS]
    observed = []
    for value in expected:
        bench.load(value)
        observed.append(bench.read())
    assert observed == expected


@pytest.mark.parametrize("bench", COUNTERS, indirect=True)
@pytest.mark.parametrize(
    ("byte", "loaded"), [("load_high", 0xA55A), ("load_low", 0x5AA5)], ids=["high", "low"]
)
def test_load_happens_only_during_the_pulse(bench: CounterBench, byte: str, loaded: int) -> None:
    """Change the bus before, during and after the pulse of an enabled load.

    Args:
        bench: Board under test.
        byte: Name of the load enable.
        loaded: Expected counter after 0xA5 was loaded into one byte of 0x5A5A.
    """
    bench.load(0x5A5A)
    bench.drive(getattr(bench.pins, byte), True)
    bench.drive_data(0x3C)
    bench.run_clock(has_pulse=False)
    bench.drive_data(None)
    observed = [bench.read()]
    bench.drive_data(0xA5)
    bench.drive(PULSE, True)
    bench.drive(PULSE, False)
    bench.drive_data(0xC3)
    bench.run_clock(has_pulse=False)
    bench.drive_data(None)
    observed.append(bench.read())
    assert observed == [0x5A5A, loaded]


@pytest.mark.parametrize("bench", COUNTERS, indirect=True)
def test_counter_holds_without_an_enable(bench: CounterBench) -> None:
    """Clock and pulse the board with a changing bus and inactive controls.

    Args:
        bench: Simulated board or circuit.
    """
    bench.load(0x5AC3)
    for value in PATTERNS:
        bench.drive_data(value)
        bench.run_clock()
    bench.drive_data(None)
    assert bench.read() == 0x5AC3


@pytest.mark.parametrize("bench", COUNTERS, indirect=True)
def test_load_does_not_count(bench: CounterBench) -> None:
    """Load one byte across borders where a stray carry or borrow would change the other.

    Args:
        bench: Simulated board or circuit.
    """
    observed = []
    for start, end in BYTE_BORDERS:
        bench.load(start)
        if start >> 8 == end >> 8:
            bench.load_byte(bench.pins.load_low, end & 0xFF)
        else:
            bench.load_byte(bench.pins.load_high, end >> 8)
        observed.append((start, bench.read()))
    assert observed == BYTE_BORDERS


@pytest.mark.parametrize(("bench", "control", "step"), DIRECTIONS, indirect=["bench"])
def test_count_crosses_every_nibble_border(bench: CounterBench, control: str, step: int) -> None:
    """Count 16 clocks from values just before each carry or borrow and before the wraparound.

    Args:
        bench: Board under test.
        control: Name of the count enable.
        step: Change per clock.
    """
    starts = INCREMENT_STARTS if step == 1 else DECREMENT_STARTS
    observed = []
    for start in starts:
        bench.load(start)
        bench.drive(getattr(bench.pins, control), True)
        for _ in range(16):
            bench.run_clock()
            observed.append(bench.read())
        bench.drive(getattr(bench.pins, control), False)
    assert observed == [start + step * i & 0xFFFF for start in starts for i in range(1, 17)]


@pytest.mark.parametrize(("bench", "control", "step"), DIRECTIONS, indirect=["bench"])
def test_count_changes_once_at_the_rising_edge(
    bench: CounterBench, control: str, step: int
) -> None:
    """Sample the counter in every phase of one enabled clock and after an idle clock.

    Args:
        bench: Board under test.
        control: Name of the count enable.
        step: Change per clock.
    """
    bench.load(0x5AC3)
    bench.drive(getattr(bench.pins, control), True)
    observed = [bench.read()]
    for level in (True, False):
        bench.drive(NOT_CLOCK, level)
        observed.append(bench.read())
    bench.drive(getattr(bench.pins, control), False)
    observed.append(bench.read())
    bench.run_clock()
    observed.append(bench.read())
    assert observed == [0x5AC3, 0x5AC3, *[0x5AC3 + step] * 3]


@pytest.mark.parametrize("bench", COUNTERS, indirect=True)
def test_counts_and_loads_alternate(bench: CounterBench) -> None:
    """Replace a byte between increments, as a jump after an instruction fetch does.

    Args:
        bench: Simulated board or circuit.
    """
    observed = []
    for enable, value in ((bench.pins.load_high, 0x7F), (bench.pins.load_low, 0xFF)):
        bench.load_byte(enable, value)
        bench.drive(bench.pins.increment, True)
        bench.run_clock()
        bench.drive(bench.pins.increment, False)
        observed.append(bench.read())
    assert observed == [0x7F01, 0x8000]


@pytest.mark.parametrize("bench", COUNTERS, indirect=True)
@pytest.mark.parametrize("control", ["load_high", "load_low", "increment"])
def test_reset_overrides_loads_and_counts(bench: CounterBench, control: str) -> None:
    """Reset without a clock, then clock an active control before and after the release.

    Args:
        bench: Board under test.
        control: Name of the active control.
    """
    bench.load(0xFFFF)
    bench.drive(RESET, True)
    observed = [bench.read()]
    bench.drive(getattr(bench.pins, control), True)
    bench.drive_data(0xFF)
    bench.run_clock()
    bench.drive(getattr(bench.pins, control), False)
    bench.drive(RESET, False)
    bench.run_clock()
    bench.drive_data(None)
    observed.append(bench.read())
    assert observed == [0x0000, 0x0000]


@pytest.mark.parametrize("bench", COUNTERS, indirect=True)
def test_bus_is_released_when_no_output_is_enabled(bench: CounterBench) -> None:
    """Expect an undriven bus for idle controls.

    Args:
        bench: Simulated board or circuit.
    """
    bench.load(0xFF00)
    assert [bench.circuit.read(pad) for pad in DATA] == [None] * 8


@pytest.mark.parametrize("bench", COUNTERS, indirect=True)
@pytest.mark.parametrize(
    ("byte", "expected"), [("read_high", 0xA5), ("read_low", 0x3C)], ids=["high", "low"]
)
def test_enabled_byte_drives_the_bus_alone(bench: CounterBench, byte: str, expected: int) -> None:
    """Expect one driver on every line while a byte is selected.

    Args:
        bench: Board under test.
        byte: Name of the output enable.
        expected: Selected byte.
    """
    bench.load(0xA53C)
    bench.drive(getattr(bench.pins, byte), False)
    assert bench.sample_data() == expected
    assert bench.circuit.contentions() == {}
