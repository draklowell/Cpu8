from collections.abc import Callable
from itertools import cycle

import pytest

from verification.computer import Computer
from verification.harness import Execution, execute, load_registers
from verification.instructions.test_arithmetic import (
    DOUBLED_VALUES,
    SINGLE_OPERAND,
    VALUES,
    Case,
    Outcome,
    emit_flags,
    emit_jumps,
    list_mnemonics,
    mark_bugs,
    read_outcomes,
    read_pushes,
    read_untouched,
    start_program,
    write_cases,
    write_preservation,
)
from verification.isa import ARITHMETIC_REGISTERS, NOT_CARRY, SIGN, ZERO, Program

LOGIC: dict[str, Callable[[int, int], int]] = {
    "nand": lambda left, right: 0xFF - (left & right),
    "xor": lambda left, right: (left | right) - (left & right),
    "nor": lambda left, right: 0xFF - (left | right),
    "not": lambda left, right: 0xFF - left,
}
PAIRS = (
    (0x00, 0x00),
    (0xFF, 0xFF),
    (0x00, 0xFF),
    (0xFF, 0x00),
    (0x33, 0x55),
    (0xCC, 0x55),
    (0x0F, 0xF0),
    (0x01, 0x01),
    (0x80, 0x80),
    (0xFE, 0x01),
    (0x7F, 0x80),
)
EDGES = (0x00, 0xFF, 0x01, 0xFE, 0x0F, 0x10, 0x7F, 0x80, 0x55, 0xAA)
SHIFTS: dict[str, Callable[[int], int]] = {
    "shl": lambda value: value * 2 % 0x100,
    "shr": lambda value: value // 2,
}
SHIFT_VALUES = (*(1 << i for i in range(8)), 0x00, 0xFF, 0xA5, 0x5A)
SHIFT_CASES = [
    Case(name, value, 0, flags)
    for name in SHIFTS
    for value, flags in zip(SHIFT_VALUES, cycle(DOUBLED_VALUES))
]
SHIFT_SEQUENCES = {
    "clear with shl": (0xFF, ("shl",) * 8, 0x00),
    "clear with shr": (0xFF, ("shr",) * 8, 0x00),
    "move low nibble up": (0xA5, ("shl",) * 4, 0x50),
    "move high nibble down": (0xA5, ("shr",) * 4, 0x0A),
    "clear bit 7": (0xC3, ("shl", "shr"), 0x43),
    "clear bit 0": (0xC3, ("shr", "shl"), 0xC2),
}
JUMP_CONDITIONS = ("p", "m", "z", "nz")
JUMP_CASES = [
    Case("xor-yl", 0x5A, 0x5A, 0),
    Case("xor-yl", 0x5A, 0xA5, 0),
    Case("nand-yl", 0xFF, 0xFF, 0),
    Case("nand-yl", 0xF0, 0x0F, 0),
    Case("nor-yl", 0xF0, 0x0F, 0),
    Case("nor-yl", 0x80, 0x01, 0),
    Case("not-ac", 0xFF, 0, 0),
    Case("not-ac", 0x7F, 0, 0),
]


def select_cases(operation: str) -> list[Case]:
    """Spread operands and flags over all operand forms of a logic operation.

    Args:
        operation: Logic operation.

    Returns:
        Four cases for each form. The accumulator as second operand always equals the first.
    """
    flags = cycle(DOUBLED_VALUES)
    selected = []
    for i, mnemonic in enumerate(list_mnemonics(operation)):
        if operation in SINGLE_OPERAND:
            operands = [(value, 0) for value in EDGES]
        elif mnemonic.endswith("-ac"):
            operands = [(value, value) for value in EDGES]
        else:
            operands = list(PAIRS)
        chosen = [operands[(4 * i + j) % len(operands)] for j in range(4)]
        selected += [Case(mnemonic, *pair, context) for pair, context in zip(chosen, flags)]
    return selected


def calculate_result(case: Case) -> int:
    """Calculate the result of a logic instruction.

    Args:
        case: Logic case.

    Returns:
        Expected destination byte.
    """
    return LOGIC[case.operation](case.left, case.right)


def write_shifts() -> Program:
    """Assemble all single shifts.

    Returns:
        Program that pushes the flags before the shift, the result and the flags after it.
    """
    program = start_program()
    for case in SHIFT_CASES:
        emit_flags(program, case.flags)
        program.emit("ldi-ac-[byte]", case.left)
        program.emit("push-fr")
        program.emit(case.mnemonic)
        program.emit("push-ac")
        program.emit("push-fr")
    program.emit("hlt")
    return program


def write_shift_sequences() -> Program:
    """Assemble repeated shifts, then one of each direction with distinct register values.

    Returns:
        Program that pushes one byte per sequence, then all arithmetic registers.
    """
    program = start_program()
    for value, mnemonics, _ in SHIFT_SEQUENCES.values():
        program.emit("ldi-ac-[byte]", value)
        for mnemonic in mnemonics:
            program.emit(mnemonic)
        program.emit("push-ac")
    load_registers(program, **VALUES)
    for mnemonic in SHIFTS:
        program.emit(mnemonic)
    for register in ARITHMETIC_REGISTERS:
        program.emit(f"push-{register}")
    program.emit("hlt")
    return program


def write_jumps() -> Program:
    """Assemble logic instructions that are followed by jumps on sign and zero.

    Returns:
        Program that pushes one byte per case and condition.
    """
    program = start_program()
    for case in JUMP_CASES:
        load_registers(program, ac=case.left, yl=case.right)
        program.emit(case.mnemonic)
        emit_jumps(program, JUMP_CONDITIONS)
    program.emit("hlt")
    return program


CASES = {operation: select_cases(operation) for operation in LOGIC}
ALL_CASES = [case for cases in CASES.values() for case in cases]


@pytest.fixture(scope="module")
def execution(computer: Computer) -> Execution:
    """Run all single logic instructions.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_cases(ALL_CASES))


@pytest.fixture(scope="module")
def outcomes(execution: Execution) -> dict[Case, Outcome]:
    """Read the results of all single logic instructions.

    Args:
        execution: Executed program.
    """
    return read_outcomes(execution, ALL_CASES)


@pytest.fixture(scope="module")
def preservation(computer: Computer) -> Execution:
    """Run the register dumps after each logic operation.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_preservation(LOGIC))


@pytest.fixture(scope="module")
def shifts(computer: Computer) -> Execution:
    """Run all single shifts.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_shifts())


@pytest.fixture(scope="module")
def shift_sequences(computer: Computer) -> Execution:
    """Run the repeated shifts.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_shift_sequences())


@pytest.fixture(scope="module")
def jumps(computer: Computer) -> Execution:
    """Run the logic instructions with their conditional jumps.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_jumps())


@pytest.mark.parametrize(
    "mnemonic", [mnemonic for operation in LOGIC for mnemonic in list_mnemonics(operation)]
)
def test_logic_result(outcomes: dict[Case, Outcome], mnemonic: str) -> None:
    """Compare the destination register.

    Args:
        outcomes: Observed outcomes.
        mnemonic: Instruction under test.
    """
    cases = [case for case in ALL_CASES if case.mnemonic == mnemonic]
    observed = {str(case): f"{outcomes[case].result:02X}" for case in cases}
    assert observed == {str(case): f"{calculate_result(case):02X}" for case in cases}


@pytest.mark.parametrize("operation", LOGIC)
def test_sign_flag_after_logic(outcomes: dict[Case, Outcome], operation: str) -> None:
    """Compare sign with bit 7 of the result and expect 0 in the unused bits.

    Args:
        outcomes: Observed outcomes.
        operation: Operation under test.
    """
    observed = {str(case): outcomes[case].flags & (SIGN | 0x1F) for case in CASES[operation]}
    assert observed == {
        str(case): SIGN if calculate_result(case) & 0x80 else 0 for case in CASES[operation]
    }


@pytest.mark.bug("BUG-001")
@pytest.mark.parametrize("is_zero", (True, False), ids=("zero", "nonzero"))
@pytest.mark.parametrize("operation", LOGIC)
def test_zero_flag_after_logic(
    outcomes: dict[Case, Outcome], operation: str, is_zero: bool
) -> None:
    """Compare the zero flag with the expected result.

    Args:
        outcomes: Observed outcomes.
        operation: Operation under test.
        is_zero: Whether to select the zero results or all others.
    """
    observed = {
        str(case): bool(outcomes[case].flags & ZERO)
        for case in CASES[operation]
        if (calculate_result(case) == 0) == is_zero
    }
    assert set(observed.values()) == {is_zero}, observed


@pytest.mark.parametrize("operation", LOGIC)
def test_logic_keeps_other_registers(preservation: Execution, operation: str) -> None:
    """Compare all registers that the operation does not write.

    Args:
        preservation: Register dumps.
        operation: Operation under test.
    """
    for dump in read_untouched(preservation, list(LOGIC), operation):
        assert dump == {name: VALUES[name] for name in dump}


@pytest.mark.parametrize(
    "condition",
    [
        pytest.param(name, marks=mark_bugs(["BUG-001"] if name in ("z", "nz") else []))
        for name in JUMP_CONDITIONS
    ],
)
def test_conditional_jump_after_logic(jumps: Execution, condition: str) -> None:
    """Compare the decisions with the expected result.

    Args:
        jumps: Results of the conditional jumps.
        condition: Condition of the jump.
    """
    offset = JUMP_CONDITIONS.index(condition)
    pushes = read_pushes(jumps, len(JUMP_CASES) * len(JUMP_CONDITIONS))
    observed = pushes[offset :: len(JUMP_CONDITIONS)]
    decisions: dict[str, Callable[[int], bool]] = {
        "p": lambda result: result < 0x80,
        "m": lambda result: result >= 0x80,
        "z": lambda result: result == 0,
        "nz": lambda result: result != 0,
    }
    assert observed == [int(decisions[condition](calculate_result(case))) for case in JUMP_CASES]


@pytest.mark.bug("BUG-006", targets=("schematic", "pcb"))
@pytest.mark.parametrize("case", SHIFT_CASES, ids=lambda case: f"{case.mnemonic}-{case.left:02X}")
def test_shift_result(shifts: Execution, case: Case) -> None:
    """Shift by one position and fill with zero, whatever the carry flag is.

    BUG-006 loads the accumulator with the opcode, which is still on the bus, and the correct
    clock edge then shifts the opcode instead of the operand.

    Args:
        shifts: Results of all shifts.
        case: Shift under test.
    """
    index = 3 * SHIFT_CASES.index(case)
    observed = read_pushes(shifts, 3 * len(SHIFT_CASES))[index + 1]
    assert f"{observed:02X}" == f"{SHIFTS[case.mnemonic](case.left):02X}"


@pytest.mark.parametrize("mnemonic", SHIFTS)
def test_shift_keeps_the_flags(shifts: Execution, mnemonic: str) -> None:
    """Compare the flags before and after shifts with all reachable flag combinations.

    Args:
        shifts: Results of all shifts.
        mnemonic: Shift under test.
    """
    pushes = read_pushes(shifts, 3 * len(SHIFT_CASES))
    indices = [3 * i for i, case in enumerate(SHIFT_CASES) if case.mnemonic == mnemonic]
    before = [pushes[i] for i in indices]
    after = [pushes[i + 2] for i in indices]
    assert after == before
    assert {flags & (SIGN | NOT_CARRY) for flags in before} == {
        0,
        SIGN,
        NOT_CARRY,
        SIGN | NOT_CARRY,
    }


@pytest.mark.bug("BUG-006", targets=("schematic", "pcb"))
@pytest.mark.parametrize("name", SHIFT_SEQUENCES)
def test_shift_sequence(shift_sequences: Execution, name: str) -> None:
    """Compare the accumulator after several shifts.

    Args:
        shift_sequences: Results of all sequences.
        name: Key of SHIFT_SEQUENCES.
    """
    observed = read_pushes(shift_sequences, len(SHIFT_SEQUENCES))
    assert observed[list(SHIFT_SEQUENCES).index(name)] == SHIFT_SEQUENCES[name][2]


def test_shift_keeps_other_registers(shift_sequences: Execution) -> None:
    """Compare all registers except the accumulator after both shifts.

    Args:
        shift_sequences: Execution of the shift sequences.
    """
    count = len(ARITHMETIC_REGISTERS)
    pushes = read_pushes(shift_sequences, len(SHIFT_SEQUENCES) + count)[-count:]
    observed = dict(zip(ARITHMETIC_REGISTERS, pushes))
    del observed["ac"]
    assert observed == {name: VALUES[name] for name in observed}


@pytest.mark.parametrize(
    "fixture", ("execution", "preservation", "shifts", "shift_sequences", "jumps")
)
def test_logic_program_uses_the_bus_as_expected(
    request: pytest.FixtureRequest, fixture: str
) -> None:
    """Compare all addresses and check that no node has two drivers.

    Args:
        request: Pytest request.
        fixture: Name of the fixture with the execution.
    """
    execution = request.getfixturevalue(fixture)
    run = execution.run
    assert run.is_halted
    assert [address for address, _ in run.writes] == [
        address for address, _, _ in execution.reference.writes
    ]
    assert not run.contentions
