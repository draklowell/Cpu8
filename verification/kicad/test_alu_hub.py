from collections.abc import Callable
from dataclasses import dataclass

import pytest
from simulator.engine.cadstar import RawNetlist

from verification.circuit import Circuit

DATA = tuple(f"BP.A{pin}" for pin in range(51, 59))
NOT_CLOCK = "BP.B73"
LOAD = {"A": "BP.A19", "B": "BP.A20"}
READ = {"A": "BP.B19", "B": "BP.B20", "result": "BP.B30"}
MODE = "BP.B37"
NOT_CARRY_IN = "BP.B38"
SELECTION = ("BP.B48", "BP.B49", "BP.B51", "BP.B52")
ZERO = "BP.A60"
NOT_CARRY_OUT = "BP.A61"
SIGN = "BP.A62"
EDGES = (0x00, 0x01, 0x08, 0x0F, 0x10, 0x35, 0x55, 0x7F, 0x80, 0xAA, 0xC6, 0xF0, 0xF1, 0xFF)
PATTERNS = (0x00, 0xFF, 0x55, 0xAA, *(1 << i for i in range(8)), *(0xFF ^ 1 << i for i in range(8)))


@dataclass(frozen=True)
class Operation:
    """ALU operation with the control levels that the microcode uses for it.

    Attributes:
        selection: Function code of the 74181.
        is_logic: Whether the mode input selects logic functions.
        has_carry_in: Whether the carry input is asserted.
        compute: Unsigned result of both operands. Bit 8 is the carry of arithmetic operations.
    """

    selection: int
    is_logic: bool
    has_carry_in: bool
    compute: Callable[[int, int], int]


OPERATIONS = {
    "add": Operation(0x9, False, False, lambda a, b: a + b),
    "adc-carry": Operation(0x9, False, True, lambda a, b: a + b + 1),
    "sub": Operation(0x6, False, True, lambda a, b: a + 0x100 - b),
    "sbb-borrow": Operation(0x6, False, False, lambda a, b: a + 0xFF - b),
    "inc": Operation(0x0, False, True, lambda a, b: a + 1),
    "icc-no-carry": Operation(0x0, False, False, lambda a, b: a),
    "dec": Operation(0xF, False, False, lambda a, b: a + 0xFF),
    "dcb-no-borrow": Operation(0xF, False, True, lambda a, b: a + 0x100),
    "nand": Operation(0x4, True, False, lambda a, b: ~(a & b) & 0xFF),
    "nor": Operation(0x1, True, False, lambda a, b: ~(a | b) & 0xFF),
    "xor": Operation(0x6, True, False, lambda a, b: a ^ b),
    "not": Operation(0x0, True, False, lambda a, b: ~a & 0xFF),
}
ARITHMETIC = [name for name, operation in OPERATIONS.items() if not operation.is_logic]
DATA_INDEPENDENT_CARRY = ("icc-no-carry", "dcb-no-borrow")


@dataclass(frozen=True)
class Outcome:
    """Settled ALU outputs of one operation.

    Attributes:
        result: Byte on the data bus.
        has_carry: Whether the carry output is asserted.
        is_negative: Level of the sign output.
    """

    result: int | None
    has_carry: bool
    is_negative: bool | None


type Outcomes = dict[str, dict[tuple[int, int], Outcome]]


def drive_data(circuit: Circuit, value: int | None) -> None:
    """Drive the data bus from outside the board, or release it.

    Args:
        circuit: Board under test.
        value: Byte to drive, or None to release the bus.
    """
    for i, pad in enumerate(DATA):
        circuit.drive(pad, None if value is None else bool(value >> i & 1))
    circuit.settle()


def read_data(circuit: Circuit, source: str) -> int | None:
    """Enable one bus driver of the board and sample the bus.

    Args:
        circuit: Board under test.
        source: Key of the driver in READ.

    Returns:
        The byte, or None when a bit is undriven.
    """
    circuit.drive(READ[source], False)
    circuit.settle()
    levels = [circuit.read(pad) for pad in DATA]
    circuit.drive(READ[source], True)
    circuit.settle()
    return None if None in levels else sum(bool(level) << i for i, level in enumerate(levels))


def load_operand(circuit: Circuit, operand: str, value: int) -> None:
    """Load an argument register with a strobe that is stable while CLK is high.

    Args:
        circuit: Board under test, with CLK low.
        operand: Key of the register in LOAD.
        value: Byte to load.
    """
    drive_data(circuit, value)
    for pad, level in (
        (LOAD[operand], False),
        (NOT_CLOCK, False),
        (NOT_CLOCK, True),
        (LOAD[operand], True),
    ):
        circuit.drive(pad, level)
        circuit.settle()
    drive_data(circuit, None)


def compute(circuit: Circuit, operation: Operation) -> Outcome:
    """Apply the control levels of an operation to the loaded operands.

    Args:
        circuit: Board under test.
        operation: Operation to select.

    Returns:
        The settled result and flags.
    """
    for i, pad in enumerate(SELECTION):
        circuit.drive(pad, bool(operation.selection >> i & 1))
    circuit.drive(MODE, operation.is_logic)
    circuit.drive(NOT_CARRY_IN, not operation.has_carry_in)
    result = read_data(circuit, "result")
    return Outcome(result, circuit.read(NOT_CARRY_OUT) is False, circuit.read(SIGN))


@pytest.fixture(scope="module")
def alu(boards: dict[str, RawNetlist]) -> Circuit:
    """Power the unmodified ALU board with all controls inactive.

    Args:
        boards: Raw netlists of the design.

    Returns:
        The settled board.
    """
    circuit = Circuit({"ALU": boards["ALU"]})
    for pad in (*LOAD.values(), *READ.values(), NOT_CLOCK, NOT_CARRY_IN):
        circuit.drive(pad, True)
    for pad in (*SELECTION, MODE):
        circuit.drive(pad, False)
    circuit.settle()
    return circuit


@pytest.fixture(scope="module")
def outcomes(alu: Circuit) -> Outcomes:
    """Run every operation over all pairs of edge operands.

    Args:
        alu: Board under test.

    Returns:
        Outcomes by operation and operand pair.
    """
    observed: Outcomes = {name: {} for name in OPERATIONS}
    for a in EDGES:
        load_operand(alu, "A", a)
        for b in EDGES:
            load_operand(alu, "B", b)
            for name, operation in OPERATIONS.items():
                observed[name][a, b] = compute(alu, operation)
    return observed


def test_argument_registers_load_and_read_back(alu: Circuit) -> None:
    """Keep two different bytes in the registers and read both over the bus.

    Args:
        alu: Simulated alu_hub board.
    """
    expected = [(value, value ^ 0x3C) for value in PATTERNS]
    observed = []
    for a, b in expected:
        load_operand(alu, "A", a)
        load_operand(alu, "B", b)
        observed.append((read_data(alu, "A"), read_data(alu, "B")))
    assert observed == expected


@pytest.mark.parametrize("operand", LOAD)
def test_argument_register_ignores_the_bus_without_a_load(alu: Circuit, operand: str) -> None:
    """Change the bus around a clock without a strobe and after the loading edge.

    Args:
        alu: Board under test.
        operand: Register to check.
    """
    load_operand(alu, operand, 0x5A)
    drive_data(alu, 0xA5)
    for level in (False, True):
        alu.drive(NOT_CLOCK, level)
        alu.settle()
    drive_data(alu, 0xC3)
    for pad in (LOAD[operand], NOT_CLOCK):
        alu.drive(pad, False)
        alu.settle()
    drive_data(alu, 0x3C)
    for pad in (NOT_CLOCK, LOAD[operand]):
        alu.drive(pad, True)
        alu.settle()
    drive_data(alu, None)
    assert read_data(alu, operand) == 0xC3


@pytest.mark.bug("BUG-006")
@pytest.mark.parametrize("operand", LOAD)
def test_strobe_during_high_clock_does_not_load(alu: Circuit, operand: str) -> None:
    """Assert the strobe while CLK is high, as the step after a rising edge does.

    Args:
        alu: Board under test.
        operand: Register to check.
    """
    load_operand(alu, operand, 0x5A)
    alu.drive(NOT_CLOCK, False)
    drive_data(alu, 0xA5)
    for pad, level in ((LOAD[operand], False), (LOAD[operand], True), (NOT_CLOCK, True)):
        alu.drive(pad, level)
        alu.settle()
    drive_data(alu, None)
    assert read_data(alu, operand) == 0x5A


def test_bus_is_released_when_no_output_is_enabled(alu: Circuit) -> None:
    """Expect an undriven bus for idle controls.

    Args:
        alu: Simulated alu_hub board.
    """
    load_operand(alu, "A", 0xFF)
    load_operand(alu, "B", 0x00)
    assert [alu.read(pad) for pad in DATA] == [None] * 8


@pytest.mark.parametrize("source", READ)
def test_enabled_output_drives_the_bus_alone(alu: Circuit, source: str) -> None:
    """Expect one driver on every line while an output is enabled.

    Args:
        alu: Board under test.
        source: Enabled output.
    """
    alu.drive(READ[source], False)
    alu.settle()
    levels = [alu.read(pad) for pad in DATA]
    contentions = alu.contentions()
    alu.drive(READ[source], True)
    alu.settle()
    assert None not in levels
    assert contentions == {}


@pytest.mark.bug("BUG-003")
@pytest.mark.parametrize(
    ("operand", "other", "name"), [("A", "B", "icc-no-carry"), ("B", "A", "add")], ids=["A", "B"]
)
def test_operand_bits_reach_the_same_result_bits(
    alu: Circuit, operand: str, other: str, name: str
) -> None:
    """Pass single bits of one operand to the result while the other operand is zero.

    Args:
        alu: Board under test.
        operand: Operand that carries the bit.
        other: Operand that stays zero.
        name: Operation whose result equals the operand.
    """
    load_operand(alu, other, 0x00)
    observed = {}
    for i in range(8):
        load_operand(alu, operand, 1 << i)
        observed[1 << i] = compute(alu, OPERATIONS[name]).result
    assert observed == {1 << i: 1 << i for i in range(8)}


@pytest.mark.bug("BUG-003")
@pytest.mark.parametrize("name", OPERATIONS)
def test_operation_result(outcomes: Outcomes, name: str) -> None:
    """Compare the result byte for all pairs of edge operands.

    Args:
        outcomes: Observed ALU outputs.
        name: Operation to check.
    """
    wrong = {
        f"{a:02X} {b:02X}": outcome.result
        for (a, b), outcome in outcomes[name].items()
        if outcome.result != OPERATIONS[name].compute(a, b) & 0xFF
    }
    assert wrong == {}


@pytest.mark.parametrize(
    "name",
    [
        name
        if name in DATA_INDEPENDENT_CARRY
        else pytest.param(name, marks=pytest.mark.bug("BUG-003"))
        for name in ARITHMETIC
    ],
)
def test_operation_carry(outcomes: Outcomes, name: str) -> None:
    """Compare the carry output, where a carry after a subtraction means no borrow.

    Args:
        outcomes: Observed ALU outputs.
        name: Arithmetic operation to check.
    """
    wrong = {
        f"{a:02X} {b:02X}": outcome.has_carry
        for (a, b), outcome in outcomes[name].items()
        if outcome.has_carry != (OPERATIONS[name].compute(a, b) > 0xFF)
    }
    assert wrong == {}


@pytest.mark.parametrize("name", OPERATIONS)
def test_sign_equals_the_top_result_bit(outcomes: Outcomes, name: str) -> None:
    """Compare the sign output with bit 7 of the byte that the board computed.

    Args:
        outcomes: Observed ALU outputs.
        name: Operation to check.
    """
    wrong = {
        f"{a:02X} {b:02X}": outcome
        for (a, b), outcome in outcomes[name].items()
        if outcome.result is None or outcome.is_negative != bool(outcome.result & 0x80)
    }
    assert wrong == {}


def test_carry_crosses_the_slices(alu: Circuit) -> None:
    """Add across the nibble border with operands that no nibble swap changes.

    Args:
        alu: Simulated alu_hub board.
    """
    observed = {}
    for value in (0x77, 0x88, 0xFF):
        load_operand(alu, "A", value)
        load_operand(alu, "B", value)
        observed[value] = (
            compute(alu, OPERATIONS["add"]).result,
            compute(alu, OPERATIONS["adc-carry"]).result,
        )
    assert observed == {0x77: (0xEE, 0xEF), 0x88: (0x10, 0x11), 0xFF: (0xFE, 0xFF)}


@pytest.mark.bug("BUG-001")
def test_zero_flag_for_every_result(alu: Circuit) -> None:
    """Pass every byte through the ALU and expect the zero flag only for 0x00.

    The low nibble of B repeats the high nibble of A, so crossed operand nibbles do not change
    the result.

    Args:
        alu: Simulated alu_hub board.
    """
    results = []
    zeros = []
    for value in range(256):
        load_operand(alu, "A", value)
        load_operand(alu, "B", value >> 4)
        results.append(compute(alu, OPERATIONS["icc-no-carry"]).result)
        if alu.read(ZERO):
            zeros.append(value)
    assert results == list(range(256))
    assert zeros == [0]
