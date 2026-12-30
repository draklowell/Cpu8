from collections.abc import Callable
from itertools import product

import pytest
from simulator.engine.entities.base import Component, Network, NetworkState
from simulator.engine.entities.ics.ic28c256 import IC28C256
from simulator.engine.entities.ics.ic74xx import IC7400, IC7402, IC7404, IC74109
from simulator.engine.entities.ics.ic74138 import IC74138
from simulator.engine.entities.ics.ic74154 import IC74154
from simulator.engine.entities.ics.ic74161 import IC74161
from simulator.engine.entities.ics.ic74181 import IC74181
from simulator.engine.entities.ics.ic74193 import IC74193
from simulator.engine.entities.ics.ic74245 import IC74245
from simulator.engine.entities.ics.ic74273 import IC74273
from simulator.engine.entities.ics.ic74573 import IC74573
from simulator.engine.entities.ics.ic74574 import IC74574

LEVELS = (False, True)
LOGIC_FUNCTIONS = (
    lambda a, b: ~a,
    lambda a, b: ~(a | b),
    lambda a, b: ~a & b,
    lambda a, b: 0,
    lambda a, b: ~(a & b),
    lambda a, b: ~b,
    lambda a, b: a ^ b,
    lambda a, b: a & ~b,
    lambda a, b: ~a | b,
    lambda a, b: ~(a ^ b),
    lambda a, b: b,
    lambda a, b: a & b,
    lambda a, b: 15,
    lambda a, b: a | ~b,
    lambda a, b: a | b,
    lambda a, b: a,
)
ARITHMETIC_TERMS = (
    lambda a, b: (a, 0),
    lambda a, b: (a | b, 0),
    lambda a, b: (a | ~b, 0),
    lambda a, b: (15, 0),
    lambda a, b: (a, a & ~b),
    lambda a, b: (a | b, a & ~b),
    lambda a, b: (a, ~b),
    lambda a, b: (a & ~b, 15),
    lambda a, b: (a, a & b),
    lambda a, b: (a, b),
    lambda a, b: (a | ~b, a & b),
    lambda a, b: (a & b, 15),
    lambda a, b: (a, a),
    lambda a, b: (a | b, a),
    lambda a, b: (a | ~b, a),
    lambda a, b: (a, 15),
)


class Socket:
    """Chip with every pin on its own net and power applied.

    Attributes:
        chip: Model under test.
        levels: Last level applied to each input pin.

    Args:
        model: Class of the chip.
        pin_count: Number of pins of the package.
    """

    def __init__(self, model: type[Component], pin_count: int) -> None:
        self.chip = model("U1", {str(pin): Network(str(pin)) for pin in range(1, pin_count + 1)})
        self.levels = {str(pin_count): True, str(pin_count // 2): False}

    def apply(self, levels: dict[int, bool]) -> None:
        """Change some inputs and let the chip react once.

        Args:
            levels: Pin numbers mapped to levels.
        """
        self.levels |= {str(pin): level for pin, level in levels.items()}
        for pin, level in self.levels.items():
            self.chip.pins[pin].set("TEST", level)
            self.chip.pins[pin].propagate()
        self.chip.propagate()
        for pin in self.chip.pins.keys() - self.levels.keys():
            self.chip.pins[pin].propagate()

    def pulse(self, pin: int, idle: bool = False) -> None:
        """Move an input away from its idle level and back.

        Args:
            pin: Pin number.
            idle: Level before and after the pulse.
        """
        self.apply({pin: not idle})
        self.apply({pin: idle})

    def read(self, *pins: int) -> int | None:
        """Read outputs as a number.

        Args:
            pins: Pin numbers from the least significant bit.

        Returns:
            The value, or None when any pin floats.
        """
        states = [self.chip.pins[str(pin)].state for pin in pins]
        if NetworkState.FLOATING in states:
            return None
        return sum((state == NetworkState.DRIVEN_HIGH) << i for i, state in enumerate(states))


def split_bits(value: int, *pins: int) -> dict[int, bool]:
    """Assign the bits of a number to pins.

    Args:
        value: Number to split.
        pins: Pin numbers from the least significant bit.

    Returns:
        Pin numbers mapped to levels.
    """
    return {pin: bool(value >> i & 1) for i, pin in enumerate(pins)}


@pytest.mark.parametrize(
    ("model", "gates", "function"),
    [
        (IC7400, ((1, 2, 3), (4, 5, 6), (9, 10, 8), (12, 13, 11)), lambda a, b: not (a and b)),
        (IC7402, ((2, 3, 1), (5, 6, 4), (8, 9, 10), (11, 12, 13)), lambda a, b: not (a or b)),
    ],
)
def test_two_input_gates(
    model: type[Component],
    gates: tuple[tuple[int, int, int], ...],
    function: Callable[[bool, bool], bool],
) -> None:
    """Check all input combinations of the four gates.

    Args:
        model: Chip model.
        gates: Two input pins and the output pin of each gate.
        function: Logic function of one gate.
    """
    socket = Socket(model, 14)
    for levels in product(LEVELS, repeat=8):
        inputs = [pin for gate in gates for pin in gate[:2]]
        socket.apply(dict(zip(inputs, levels)))
        expected = [function(*levels[2 * i : 2 * i + 2]) for i in range(4)]
        assert [bool(socket.read(gate[2])) for gate in gates] == expected


def test_7404_inverts_each_input() -> None:
    """Check all input combinations of the six inverters."""
    socket = Socket(IC7404, 14)
    for value in range(64):
        socket.apply(split_bits(value, 1, 3, 5, 9, 11, 13))
        assert socket.read(2, 4, 6, 8, 10, 12) == value ^ 0x3F


@pytest.mark.parametrize(
    ("clear", "j", "not_k", "clock", "preset", "q", "not_q"),
    [(1, 2, 3, 4, 5, 6, 7), (15, 14, 13, 12, 11, 10, 9)],
)
def test_74109_function_table(
    clear: int, j: int, not_k: int, clock: int, preset: int, q: int, not_q: int
) -> None:
    """Check set, clear, hold, toggle and load of both flip-flops.

    Args:
        clear: Clear pin, active low.
        j: J pin.
        not_k: Inverted K pin.
        clock: Clock pin.
        preset: Preset pin, active low.
        q: Output pin.
        not_q: Inverted output pin.
    """
    socket = Socket(IC74109, 16)
    idle = {pin: True for pin in (1, 5, 11, 15)} | {pin: False for pin in (2, 3, 4, 12, 13, 14)}
    socket.apply(idle)
    for state, j_level, not_k_level in product(LEVELS, repeat=3):
        socket.pulse(preset if state else clear, idle=True)
        assert (socket.read(q), socket.read(not_q)) == (state, not state)
        socket.apply({j: j_level, not_k: not_k_level})
        assert socket.read(q) == state
        socket.pulse(clock)
        expected = not state if j_level and not not_k_level else state
        expected = j_level if j_level == not_k_level else expected
        assert (socket.read(q), socket.read(not_q)) == (expected, not expected)


def test_74109_ignores_a_clock_that_rose_during_clear() -> None:
    """Release the clear input while the clock is high."""
    socket = Socket(IC74109, 16)
    socket.apply({1: False, 5: True, 2: True, 3: True, 4: False, 11: True, 15: True})
    socket.apply({4: True})
    socket.apply({1: True})
    assert socket.read(6) == 0


def test_74138_function_table() -> None:
    """Check all select and enable combinations."""
    socket = Socket(IC74138, 16)
    for value in range(64):
        socket.apply(split_bits(value, 1, 2, 3, 4, 5, 6))
        expected = 0xFF ^ (1 << (value & 7) if value >> 3 == 0b100 else 0)
        assert socket.read(15, 14, 13, 12, 11, 10, 9, 7) == expected


def test_74154_function_table() -> None:
    """Check all select and enable combinations."""
    socket = Socket(IC74154, 24)
    for value in range(64):
        socket.apply(split_bits(value, 23, 22, 21, 20, 18, 19))
        expected = 0xFFFF ^ (1 << (value & 15) if value >> 4 == 0 else 0)
        assert socket.read(*range(1, 12), *range(13, 18)) == expected


def test_74161_counts_loads_and_clears() -> None:
    """Check counting, carry, synchronous load and asynchronous clear."""
    socket = Socket(IC74161, 16)
    outputs = (14, 13, 12, 11)
    socket.apply({1: False, 2: False, 7: True, 9: True, 10: True} | split_bits(0, 3, 4, 5, 6))
    socket.apply({1: True})
    for value in range(1, 34):
        socket.pulse(2)
        assert (socket.read(*outputs), socket.read(15)) == (value & 15, value & 15 == 15)
    for count_enables in ((False, True), (True, False)):
        socket.apply(dict(zip((7, 10), count_enables)))
        socket.pulse(2)
        assert socket.read(*outputs) == 1
    for value in range(16):
        socket.apply({9: False} | split_bits(value, 3, 4, 5, 6))
        assert socket.read(*outputs) == (value - 1 if value else 1)
        socket.pulse(2)
        assert socket.read(*outputs) == value
    socket.apply({1: False})
    assert socket.read(*outputs) == 0
    socket.apply({2: True, 9: True, 7: True, 10: True})
    socket.apply({1: True})
    assert socket.read(*outputs) == 0


@pytest.mark.parametrize("select", range(16))
def test_74181_function_table(select: int) -> None:
    """Compare results and carry with the datasheet functions for all operands.

    Args:
        select: Function select code.
    """
    socket = Socket(IC74181, 24)
    for a, b, has_carry in product(range(16), range(16), LEVELS):
        inputs = split_bits(a, 2, 23, 21, 19) | split_bits(b, 1, 22, 20, 18)
        inputs |= split_bits(select, 6, 5, 4, 3) | {7: not has_carry}
        socket.apply(inputs | {8: True})
        assert socket.read(9, 10, 11, 13) == LOGIC_FUNCTIONS[select](a, b) & 15
        socket.apply({8: False})
        total = sum(term & 15 for term in ARITHMETIC_TERMS[select](a, b)) + has_carry
        assert (socket.read(9, 10, 11, 13), socket.read(16)) == (total & 15, total < 16)


def start_counter(value: int) -> Socket:
    """Load a 74193 with both count inputs high.

    Args:
        value: Initial count.

    Returns:
        The loaded counter.
    """
    socket = Socket(IC74193, 16)
    socket.apply({4: True, 5: True, 11: False, 14: False} | split_bits(value, 15, 1, 10, 9))
    socket.apply({11: True} | split_bits(~value, 15, 1, 10, 9))
    return socket


@pytest.mark.parametrize("value", range(16))
def test_74193_counts_on_the_rising_edge(value: int) -> None:
    """Check both directions, including carry and borrow.

    Args:
        value: Loaded start value.
    """
    for pin, step, border, output in ((5, 1, 15, 12), (4, -1, 0, 13)):
        socket = start_counter(value)
        assert (socket.read(3, 2, 6, 7), socket.read(12, 13)) == (value, 3)
        socket.apply({pin: False})
        assert (socket.read(3, 2, 6, 7), socket.read(output)) == (value, value != border)
        socket.apply({pin: True})
        assert (socket.read(3, 2, 6, 7), socket.read(12, 13)) == ((value + step) & 15, 3)


@pytest.mark.parametrize(("pulsed", "other"), [(5, 4), (4, 5)])
def test_74193_needs_the_other_count_input_high(pulsed: int, other: int) -> None:
    """Expect no count while the other count input is low.

    Args:
        pulsed: Count pin that receives a pulse.
        other: Count pin that is held low.
    """
    socket = start_counter(6)
    socket.apply({other: False})
    socket.pulse(pulsed, idle=True)
    assert socket.read(3, 2, 6, 7) == 6


def test_74193_clear_overrides_load_and_neither_counts_when_released() -> None:
    """Clear during a load, then release both inputs."""
    socket = start_counter(9)
    socket.apply({11: False, 14: True, 5: False})
    assert socket.read(3, 2, 6, 7) == 0
    socket.apply({5: True})
    socket.apply({11: True, 14: False})
    assert socket.read(3, 2, 6, 7) == 0


def test_74245_direction_and_isolation() -> None:
    """Check both directions and the disabled state."""
    a, b = (2, 3, 4, 5, 6, 7, 8, 9), (18, 17, 16, 15, 14, 13, 12, 11)
    for value in (0x00, 0x01, 0x55, 0x80, 0xAA, 0xFF):
        for is_a_to_b, source, target in ((True, a, b), (False, b, a)):
            socket = Socket(IC74245, 20)
            socket.apply({1: is_a_to_b, 19: False} | split_bits(value, *source))
            assert socket.read(*target) == value
            socket.apply({19: True})
            assert socket.read(*target) is None


def test_74273_loads_on_the_rising_edge_and_clears() -> None:
    """Check load, hold and asynchronous clear."""
    socket = Socket(IC74273, 20)
    data, outputs = (3, 4, 7, 8, 13, 14, 17, 18), (2, 5, 6, 9, 12, 15, 16, 19)
    socket.apply({1: True, 11: False} | split_bits(0xA5, *data))
    socket.apply({11: True})
    assert socket.read(*outputs) == 0xA5
    socket.apply(split_bits(0x3C, *data))
    socket.apply({11: False})
    assert socket.read(*outputs) == 0xA5
    socket.apply({1: False})
    assert socket.read(*outputs) == 0


@pytest.mark.parametrize(("model", "is_latch"), [(IC74573, True), (IC74574, False)])
def test_74573_is_transparent_and_74574_is_edge_triggered(
    model: type[Component], is_latch: bool
) -> None:
    """Change the data while the clock is high and compare the outputs.

    Args:
        model: Chip model.
        is_latch: Whether the chip is transparent while the clock is high.
    """
    socket = Socket(model, 20)
    data, outputs = range(2, 10), range(19, 11, -1)
    socket.apply({1: False, 11: False} | split_bits(0x96, *data))
    socket.apply({11: True})
    assert socket.read(*outputs) == 0x96
    socket.apply(split_bits(0x4B, *data))
    assert socket.read(*outputs) == (0x4B if is_latch else 0x96)
    held = socket.read(*outputs)
    socket.apply({11: False})
    socket.apply(split_bits(0xFF, *data))
    assert socket.read(*outputs) == held
    socket.apply({1: True})
    assert socket.read(*outputs) is None
    socket.pulse(11)
    socket.apply({1: False})
    assert socket.read(*outputs) == 0xFF


def test_28c256_address_lines_delay_and_output_enable() -> None:
    """Check every address line, the access delay and the disabled state."""
    socket = Socket(IC28C256, 28)
    address = (10, 9, 8, 7, 6, 5, 4, 3, 25, 24, 21, 23, 2, 26, 1)
    outputs = (11, 12, 13, 15, 16, 17, 18, 19)
    contents = {1 << line: 0x81 + line for line in range(15)} | {0: 0xFF}
    rom = socket.chip
    assert isinstance(rom, IC28C256)
    for location, value in contents.items():
        rom.load_data([value], location)
    for _ in range(10):
        socket.apply({20: False, 22: False, 27: True} | split_bits(0, *address))
    for location, value in contents.items():
        for _ in range(9):
            socket.apply(split_bits(location, *address))
            assert socket.read(*outputs) != value
        socket.apply({})
        assert socket.read(*outputs) == value
    for disabled in (20, 22):
        for _ in range(10):
            socket.apply({disabled: True})
        assert socket.read(*outputs) is None
        socket.apply({disabled: False})
