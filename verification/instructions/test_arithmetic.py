from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from itertools import product

import pytest

from verification.computer import Computer
from verification.harness import STACK, Execution, execute, load_registers
from verification.isa import ARITHMETIC_REGISTERS, CONDITIONS, NOT_CARRY, SIGN, ZERO, Program

DOUBLED_VALUES = {
    0: 0x81,
    NOT_CARRY: 0x01,
    SIGN: 0xC0,
    SIGN | NOT_CARRY: 0x40,
    ZERO: 0x80,
    ZERO | NOT_CARRY: 0x00,
}
VALUES = dict(zip(ARITHMETIC_REGISTERS, (0x11, 0x2D, 0x4B, 0x87, 0x5A, 0xB4)))
EDGES = (0x00, 0x01, 0x0F, 0x10, 0x7F, 0x80, 0xFE, 0xFF)
PAIRS = (
    (0x00, 0x00),
    (0x00, 0x01),
    (0x01, 0xFF),
    (0xFF, 0x01),
    (0x0F, 0x01),
    (0x10, 0x01),
    (0x7F, 0x01),
    (0x80, 0x7F),
    (0x80, 0x80),
    (0xFE, 0xFF),
    (0xFF, 0xFE),
    (0x5A, 0xA5),
)
TOTALS: dict[str, Callable[[int, int, int], int]] = {
    "add": lambda left, right, carry: left + right,
    "sub": lambda left, right, carry: left - right,
    "cmp": lambda left, right, carry: left - right,
    "inc": lambda left, right, carry: left + 1,
    "dec": lambda left, right, carry: left - 1,
    "adc": lambda left, right, carry: left + right + carry,
    "icc": lambda left, right, carry: left + carry,
    "sbb": lambda left, right, carry: left - right - 1 + carry,
    "dcb": lambda left, right, carry: left - 1 + carry,
}
SUBTRACTIONS = {"sub", "cmp", "dec", "sbb", "dcb"}
SINGLE_OPERAND = {"inc", "dec", "icc", "dcb", "not", "shl", "shr"}
CARRY_CONSUMERS = {"adc", "icc", "sbb", "dcb"}
KINDS = ("plain", "kept", "changed", "equal")
RESULT_BUGS = {
    ("adc", "changed"): ("BUG-006",),
    ("icc", "changed"): ("BUG-006",),
    ("sbb", "kept"): ("BUG-011",),
    ("dcb", "kept"): ("BUG-011",),
    ("sbb", "changed"): ("BUG-006", "BUG-011"),
    ("dcb", "changed"): ("BUG-006", "BUG-011"),
    ("sbb", "equal"): ("BUG-011",),
    ("dcb", "equal"): ("BUG-011",),
}
CARRY_BUGS = {("sbb", "equal"): ("BUG-011",), ("dcb", "equal"): ("BUG-011",)}
COMPARISONS = ((0x20, 0x20), (0x21, 0x20), (0x20, 0x21), (0x00, 0xFF), (0xFF, 0x00), (0x80, 0x7F))
LOOP_COUNT = 3


@dataclass(frozen=True)
class Case:
    """One ALU or shift instruction with its operands and the flags before it.

    Attributes:
        mnemonic: Canonical mnemonic.
        left: Value of the accumulator, or of the only operand.
        right: Second operand, or 0 for instructions with one operand.
        flags: Flags before the instruction, one of the keys of DOUBLED_VALUES.
    """

    mnemonic: str
    left: int
    right: int
    flags: int

    @property
    def operation(self) -> str:
        """Name of the operation without the operand."""
        return self.mnemonic.split("-")[0].removesuffix("i")

    @property
    def source(self) -> str:
        """Register that holds the last operand, or [byte] for an immediate."""
        return self.mnemonic.partition("-")[2] or "ac"

    @property
    def destination(self) -> str:
        """Register that receives the result."""
        return self.source if self.operation in SINGLE_OPERAND else "ac"

    @property
    def carry(self) -> int:
        """Carry before the instruction."""
        return int(not self.flags & NOT_CARRY)

    def __str__(self) -> str:
        return f"{self.mnemonic} {self.left:02X} {self.right:02X} carry {self.carry}"


@dataclass(frozen=True)
class Outcome:
    """Destination register and flags after an instruction.

    Attributes:
        result: Destination register. For cmp this is the accumulator.
        flags: Flag register.
    """

    result: int
    flags: int


@dataclass(frozen=True)
class Chain:
    """Addition or subtraction of integers with several bytes.

    Attributes:
        mnemonics: Instruction for each byte, starting with the lowest.
        left: First operand.
        right: Second operand, which is 1 for increments and decrements.
        bugs: Bugs that change the result.
        carry_bugs: Bugs that change the final carry.
    """

    mnemonics: tuple[str, ...]
    left: int
    right: int
    bugs: tuple[str, ...] = ()
    carry_bugs: tuple[str, ...] = ()

    def __str__(self) -> str:
        width = 2 * len(self.mnemonics)
        return f"{self.mnemonics[0]}-{self.left:0{width}X}-{self.right:0{width}X}"


ADD = ("add-yl", "adc-yh")
SUB = ("sub-yl", "sbb-yh")
INC = ("inc-ac", "icc-xh")
DEC = ("dec-ac", "dcb-xh")
ADD_IMMEDIATE = ("addi-[byte]", "adci-[byte]", "adci-[byte]")
SUB_IMMEDIATE = ("subi-[byte]", "sbbi-[byte]", "sbbi-[byte]")
CHAINS = (
    Chain(ADD, 0x0102, 0x0304),
    Chain(ADD, 0xF0FF, 0x2001),
    Chain(ADD, 0xFFFF, 0x0001),
    Chain(ADD, 0x00FF, 0x0001, ("BUG-006",)),
    Chain(ADD, 0x7FFF, 0x0001, ("BUG-006",)),
    Chain(ADD, 0x8000, 0x8000, ("BUG-006",)),
    Chain(INC, 0x0001, 1),
    Chain(INC, 0xFFFF, 1),
    Chain(INC, 0x00FF, 1, ("BUG-006",)),
    Chain(INC, 0x7FFF, 1, ("BUG-006",)),
    Chain(SUB, 0x0503, 0x0201, ("BUG-011",)),
    Chain(SUB, 0x0100, 0x0201, ("BUG-011",)),
    Chain(SUB, 0x0500, 0x0201, ("BUG-006", "BUG-011")),
    Chain(SUB, 0x0205, 0x0501, ("BUG-006", "BUG-011")),
    Chain(SUB, 0x0503, 0x0501, ("BUG-011",), ("BUG-011",)),
    Chain(SUB, 0x0500, 0x0501, ("BUG-011",), ("BUG-011",)),
    Chain(DEC, 0x0102, 1, ("BUG-011",)),
    Chain(DEC, 0x0100, 1, ("BUG-006", "BUG-011")),
    Chain(DEC, 0x0002, 1, ("BUG-011",), ("BUG-011",)),
    Chain(DEC, 0x0000, 1, ("BUG-011",), ("BUG-011",)),
    Chain(ADD_IMMEDIATE, 0xFFFFFF, 0x000001),
    Chain(ADD_IMMEDIATE, 0x00FFFF, 0x000001, ("BUG-006",)),
    Chain(SUB_IMMEDIATE, 0x030303, 0x010101, ("BUG-011",)),
)


def list_mnemonics(operation: str) -> list[str]:
    """List all operand forms of an ALU operation.

    Args:
        operation: Operation without the immediate suffix.

    Returns:
        Canonical mnemonics in opcode order.
    """
    mnemonics = [f"{operation}-{register}" for register in ARITHMETIC_REGISTERS]
    return mnemonics if operation in SINGLE_OPERAND else [*mnemonics, f"{operation}i-[byte]"]


def calculate_total(case: Case) -> int:
    """Calculate the exact result, which can be negative or exceed one byte.

    Args:
        case: Arithmetic case.

    Returns:
        The integer result. Subtractions borrow when carry is 0.
    """
    return TOTALS[case.operation](case.left, case.right, case.carry)


def calculate_carry(case: Case) -> int:
    """Calculate the carry, where 1 after a subtraction means that no borrow occurred.

    Args:
        case: Arithmetic case.

    Returns:
        Carry after the instruction.
    """
    total = calculate_total(case)
    return int(total >= 0 if case.operation in SUBTRACTIONS else total > 0xFF)


def classify_carry(case: Case) -> str:
    """Separate the operands for which BUG-006 and BUG-011 have different effects.

    BUG-011 inverts the borrow, so alone it breaks every sbb and dcb. BUG-006 replaces the carry
    input by the carry output of the same instruction. It is harmless when both are equal. When
    they differ, the two bugs cancel each other in sbb and dcb, so the boards return the correct
    value until one of the bugs is fixed. With equal operands the borrow decides the carry output,
    and BUG-006 then hides BUG-011 on the boards.

    Args:
        case: Arithmetic case.

    Returns:
        One of KINDS. "plain" marks instructions that ignore the carry flag.
    """
    if case.operation not in CARRY_CONSUMERS:
        return "plain"
    if case.operation in SUBTRACTIONS and case.left == case.right:
        return "equal"
    return "kept" if calculate_carry(case) == case.carry else "changed"


def list_operands(mnemonic: str) -> list[tuple[int, int]]:
    """List the operands of an instruction.

    Args:
        mnemonic: Canonical mnemonic.

    Returns:
        Pairs with 0 as the second value for one operand and equal values for the accumulator.
    """
    operation, _, source = mnemonic.partition("-")
    if operation in SINGLE_OPERAND:
        return [(value, 0) for value in EDGES]
    return [(value, value) for value in EDGES] if source == "ac" else list(PAIRS)


def select_cases(operation: str) -> list[Case]:
    """Spread operands, carry and other flags over all operand forms of an operation.

    Args:
        operation: Arithmetic operation.

    Returns:
        Four cases for each form, or two for each kind when the operation uses the carry flag.
    """
    selected = []
    for i, mnemonic in enumerate(list_mnemonics(operation)):
        groups: dict[str, list[Case]] = {kind: [] for kind in KINDS}
        contexts = product(list_operands(mnemonic), (NOT_CARRY, 0))
        for j, ((left, right), carry) in enumerate(contexts):
            case = Case(mnemonic, left, right, carry | (0, SIGN, ZERO)[j % 3])
            groups[classify_carry(case)].append(case)
        for kind, cases in groups.items():
            count = min(4 if kind == "plain" else 2, len(cases))
            selected += [cases[(i * count + j) % len(cases)] for j in range(count)]
    return selected


def emit_flags(program: Program, flags: int) -> None:
    """Set the flags by doubling a value in the accumulator.

    Logisim 3.9.0 cannot load ones into the flag register from the bus.

    Args:
        program: Program to extend.
        flags: Flags to set, one of the keys of DOUBLED_VALUES.
    """
    program.emit("ldi-ac-[byte]", DOUBLED_VALUES[flags])
    program.emit("add-ac")


def emit_case(program: Program, case: Case) -> None:
    """Set the flags, run one instruction and push its destination and the flags.

    Args:
        program: Program to extend.
        case: Instruction to run.
    """
    emit_flags(program, case.flags)
    if case.operation in SINGLE_OPERAND:
        load_registers(program, **{case.source: case.left})
    else:
        load_registers(program, ac=case.left)
        if case.source not in ("ac", "[byte]"):
            load_registers(program, **{case.source: case.right})
    program.emit(case.mnemonic, case.right if case.source == "[byte]" else 0)
    program.emit(f"push-{case.destination}")
    program.emit("push-fr")


def start_program() -> Program:
    """Begin a program that stores its results on the stack.

    Returns:
        Program with an initialized stack pointer.
    """
    program = Program()
    program.emit("ldi-sp-[word]", STACK)
    return program


def write_cases(cases: Iterable[Case]) -> Program:
    """Assemble a sequence of cases.

    Args:
        cases: Instructions to run.

    Returns:
        Program that pushes two bytes per case.
    """
    program = start_program()
    for case in cases:
        emit_case(program, case)
    program.emit("hlt")
    return program


def read_pushes(execution: Execution, count: int) -> list[int]:
    """Read the bytes that a program pushed first.

    Args:
        execution: Finished program.
        count: Number of bytes.

    Returns:
        Bytes in the order of the push instructions.
    """
    return [execution.run.memory[STACK - i] for i in range(count)]


def read_outcomes(execution: Execution, cases: list[Case]) -> dict[Case, Outcome]:
    """Read the results of write_cases.

    Args:
        execution: Finished program.
        cases: Cases in program order.

    Returns:
        Observed outcomes by case.
    """
    pushes = read_pushes(execution, 2 * len(cases))
    return dict(zip(cases, map(Outcome, pushes[::2], pushes[1::2])))


def write_preservation(operations: Iterable[str]) -> Program:
    """Assemble register dumps after each operation.

    A binary operation runs with all operand forms before one dump. A unary operation changes
    its operand, so it runs on one half of the registers at a time and has two dumps.

    Args:
        operations: ALU operations without the immediate suffix.

    Returns:
        Program that pushes all arithmetic registers per dump.
    """
    program = start_program()
    for operation in operations:
        mnemonics = list_mnemonics(operation)
        halves = [mnemonics[:3], mnemonics[3:]] if operation in SINGLE_OPERAND else [mnemonics]
        for half in halves:
            load_registers(program, **VALUES)
            for mnemonic in half:
                program.emit(mnemonic, 0x3C if "[byte]" in mnemonic else 0)
            for register in ARITHMETIC_REGISTERS:
                program.emit(f"push-{register}")
    program.emit("hlt")
    return program


def read_untouched(
    execution: Execution, operations: list[str], operation: str
) -> list[dict[str, int]]:
    """Read the registers that an operation of write_preservation must not change.

    Args:
        execution: Finished program.
        operations: Operations in program order.
        operation: Operation to read.

    Returns:
        Registers by name for each dump of the operation.
    """
    counts = [2 if name in SINGLE_OPERAND else 1 for name in operations]
    index = operations.index(operation)
    start, count, size = sum(counts[:index]), counts[index], len(ARITHMETIC_REGISTERS)
    pushes = read_pushes(execution, (start + count) * size)
    dumps = [
        dict(zip(ARITHMETIC_REGISTERS, pushes[(start + i) * size : (start + i + 1) * size]))
        for i in range(count)
    ]
    if count == 2:
        written = [ARITHMETIC_REGISTERS[:3], ARITHMETIC_REGISTERS[3:]]
    else:
        written = [() if operation == "cmp" else ("ac",)]
    return [
        {name: value for name, value in dump.items() if name not in names}
        for dump, names in zip(dumps, written)
    ]


def emit_jumps(program: Program, conditions: Iterable[str]) -> None:
    """Push 1 for each conditional jump that is taken and 0 for each that is not.

    Args:
        program: Program to extend.
        conditions: Keys of CONDITIONS.
    """
    for condition in conditions:
        program.emit("ldi-xh-[byte]", 1)
        jump = program.emit(f"j{condition}-[word]")
        program.emit("ldi-xh-[byte]", 0)
        program.patch(jump, program.address)
        program.emit("push-xh")


def write_comparisons() -> Program:
    """Assemble comparisons that are followed by every conditional jump.

    Returns:
        Program that pushes one byte per comparison and condition.
    """
    program = start_program()
    for left, right in COMPARISONS:
        load_registers(program, ac=left, yl=right)
        program.emit("cmp-yl")
        emit_jumps(program, CONDITIONS)
    program.emit("hlt")
    return program


def write_countdown() -> Program:
    """Assemble a loop that ends when a decrement gives zero.

    Returns:
        Program that pushes the number of iterations.
    """
    program = start_program()
    load_registers(program, ac=LOOP_COUNT, yl=0)
    start = program.emit("inc-yl")
    program.emit("dec-ac")
    program.emit("jnz-[word]", start)
    program.emit("push-yl")
    program.emit("hlt")
    return program


def write_chains() -> Program:
    """Assemble all multi-byte calculations.

    Returns:
        Program that pushes the result bytes from the lowest and then the flags.
    """
    program = start_program()
    for chain in CHAINS:
        size = len(chain.mnemonics)
        if chain.mnemonics in (ADD_IMMEDIATE, SUB_IMMEDIATE):
            operands = zip(
                chain.left.to_bytes(size, "little"), chain.right.to_bytes(size, "little")
            )
            for mnemonic, (left, right) in zip(chain.mnemonics, operands):
                program.emit("ldi-ac-[byte]", left)
                program.emit(mnemonic, right)
                program.emit("push-ac")
        elif chain.mnemonics in (INC, DEC):
            program.emit("ldi-x-[word]", chain.left)
            for mnemonic in chain.mnemonics:
                program.emit(mnemonic)
            program.emit("push-ac")
            program.emit("push-xh")
        else:
            program.emit("ldi-x-[word]", chain.left)
            program.emit("ldi-y-[word]", chain.right)
            program.emit(chain.mnemonics[0])
            program.emit("push-ac")
            program.emit("mov-ac-xh")
            program.emit(chain.mnemonics[1])
            program.emit("push-ac")
        program.emit("push-fr")
    program.emit("hlt")
    return program


def mark_bugs(bugs: Sequence[str]) -> list[pytest.MarkDecorator]:
    """Build the marks of a test parameter.

    BUG-006 changes instruction results only on the boards.

    Args:
        bugs: Identifiers of known bugs, which can be empty.

    Returns:
        One marker per bug.
    """
    return [
        pytest.mark.bug(bug, targets=("schematic", "pcb"))
        if bug == "BUG-006"
        else pytest.mark.bug(bug)
        for bug in bugs
    ]


def read_results(outcomes: dict[Case, Outcome], operation: str) -> dict[Case, int]:
    """Read the results that the flags of an operation must describe.

    Args:
        outcomes: Observed outcomes.
        operation: Arithmetic operation.

    Returns:
        Observed results by case, or calculated differences for cmp, which stores none.
    """
    return {
        case: calculate_total(case) & 0xFF if operation == "cmp" else outcomes[case].result
        for case in CASES[operation]
    }


def calculate_chain(chain: Chain) -> int:
    """Calculate a multi-byte sum or difference.

    Args:
        chain: Calculation to evaluate.

    Returns:
        The integer result, which can be negative or exceed the number of bytes.
    """
    is_subtraction = chain.mnemonics in (SUB, DEC, SUB_IMMEDIATE)
    return chain.left - chain.right if is_subtraction else chain.left + chain.right


def read_chain(execution: Execution, chain: Chain) -> bytes:
    """Read the bytes that one chain pushed.

    Args:
        execution: Results of all chains.
        chain: Calculation to read.

    Returns:
        Result bytes from the lowest, followed by the flags.
    """
    start = sum(len(other.mnemonics) + 1 for other in CHAINS[: CHAINS.index(chain)])
    stop = start + len(chain.mnemonics) + 1
    return bytes(read_pushes(execution, stop)[start:])


CASES = {operation: select_cases(operation) for operation in TOTALS}
ALL_CASES = [case for cases in CASES.values() for case in cases]
MNEMONIC_GROUPS = dict.fromkeys(
    (case.operation, case.mnemonic, classify_carry(case)) for case in ALL_CASES
)
OPERATION_GROUPS = dict.fromkeys((case.operation, classify_carry(case)) for case in ALL_CASES)


@pytest.fixture(scope="module")
def execution(computer: Computer) -> Execution:
    """Run all single instructions.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_cases(ALL_CASES))


@pytest.fixture(scope="module")
def outcomes(execution: Execution) -> dict[Case, Outcome]:
    """Read the results of all single instructions.

    Args:
        execution: Executed program.
    """
    return read_outcomes(execution, ALL_CASES)


@pytest.fixture(scope="module")
def preservation(computer: Computer) -> Execution:
    """Run the register dumps after each operation.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_preservation(TOTALS))


@pytest.fixture(scope="module")
def comparisons(computer: Computer) -> Execution:
    """Run the comparisons with their conditional jumps.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_comparisons())


@pytest.fixture(scope="module")
def chains(computer: Computer) -> Execution:
    """Run the multi-byte calculations.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_chains())


@pytest.mark.parametrize(
    ("mnemonic", "kind"),
    [
        pytest.param(mnemonic, kind, marks=mark_bugs(RESULT_BUGS.get((operation, kind), ())))
        for operation, mnemonic, kind in MNEMONIC_GROUPS
    ],
)
def test_result(outcomes: dict[Case, Outcome], mnemonic: str, kind: str) -> None:
    """Compare the destination register, which is the unchanged accumulator for cmp.

    Args:
        outcomes: Observed outcomes.
        mnemonic: Instruction under test.
        kind: Relation between the carry before and after the instruction.
    """
    cases = [
        case for case in ALL_CASES if case.mnemonic == mnemonic and classify_carry(case) == kind
    ]
    observed = {str(case): f"{outcomes[case].result:02X}" for case in cases}
    assert observed == {
        str(case): f"{case.left if case.operation == 'cmp' else calculate_total(case) & 0xFF:02X}"
        for case in cases
    }


@pytest.mark.parametrize(
    ("operation", "kind"),
    [
        pytest.param(*group, marks=mark_bugs(CARRY_BUGS.get(group, ())))
        for group in OPERATION_GROUPS
    ],
)
def test_carry_flag(outcomes: dict[Case, Outcome], operation: str, kind: str) -> None:
    """Compare carry, which is stored inverted and means no borrow after a subtraction.

    Args:
        outcomes: Observed outcomes.
        operation: Operation under test.
        kind: Relation between the carry before and after the instruction.
    """
    cases = [case for case in CASES[operation] if classify_carry(case) == kind]
    observed = {str(case): int(not outcomes[case].flags & NOT_CARRY) for case in cases}
    assert observed == {str(case): calculate_carry(case) for case in cases}


@pytest.mark.parametrize("operation", TOTALS)
def test_sign_flag(outcomes: dict[Case, Outcome], operation: str) -> None:
    """Compare sign with bit 7 of the stored result, or of the expected difference for cmp.

    Args:
        outcomes: Observed outcomes.
        operation: Operation under test.
    """
    results = read_results(outcomes, operation)
    observed = {str(case): bool(outcomes[case].flags & SIGN) for case in results}
    assert observed == {str(case): result >= 0x80 for case, result in results.items()}


@pytest.mark.bug("BUG-001")
@pytest.mark.parametrize("is_zero", (True, False), ids=("zero", "nonzero"))
@pytest.mark.parametrize("operation", TOTALS)
def test_zero_flag(outcomes: dict[Case, Outcome], operation: str, is_zero: bool) -> None:
    """Compare the zero flag with the stored result, or with the expected difference for cmp.

    Args:
        outcomes: Observed outcomes.
        operation: Operation under test.
        is_zero: Whether to select the zero results or all others.
    """
    results = read_results(outcomes, operation)
    observed = {
        str(case): bool(outcomes[case].flags & ZERO)
        for case, result in results.items()
        if (result == 0) == is_zero
    }
    assert observed
    assert set(observed.values()) == {is_zero}, observed


@pytest.mark.bug("BUG-008")
def test_cmp_of_equal_operands_sets_carry_and_clears_sign(outcomes: dict[Case, Outcome]) -> None:
    """Guard against a comparison that subtracts one too much.

    Args:
        outcomes: Observed outcomes.
    """
    cases = [case for case in CASES["cmp"] if case.left == case.right]
    observed = {str(case): outcomes[case].flags & (NOT_CARRY | SIGN) for case in cases}
    assert observed == {str(case): 0 for case in cases}


def test_alu_instruction_clears_the_unused_flag_bits(computer: Computer) -> None:
    """Load ones into bits 0 to 4 of the flag register before an addition.

    Args:
        computer: Design under test.
    """
    program = start_program()
    load_registers(program, fr=0x1F, ac=0x12)
    program.emit("addi-[byte]", 0x34)
    program.emit("push-fr")
    program.emit("hlt")
    execution = execute(computer, program)
    assert execution.run.is_halted
    assert read_pushes(execution, 1)[0] & (0x1F | SIGN | NOT_CARRY) == NOT_CARRY


@pytest.mark.parametrize("operation", TOTALS)
def test_other_registers_keep_their_values(preservation: Execution, operation: str) -> None:
    """Compare all registers that the operation does not write.

    Args:
        preservation: Register dumps.
        operation: Operation under test.
    """
    for dump in read_untouched(preservation, list(TOTALS), operation):
        assert dump == {name: VALUES[name] for name in dump}


@pytest.mark.parametrize(
    "condition",
    [
        pytest.param(name, marks=mark_bugs(["BUG-001"] if name in ("z", "nz") else []))
        for name in CONDITIONS
    ],
)
def test_conditional_jump_after_cmp(comparisons: Execution, condition: str) -> None:
    """Compare the decisions with the relation of the operands.

    Args:
        comparisons: Results of the comparisons.
        condition: Condition of the jump.
    """
    offset = list(CONDITIONS).index(condition)
    pushes = read_pushes(comparisons, len(COMPARISONS) * len(CONDITIONS))
    observed = pushes[offset :: len(CONDITIONS)]
    relations: dict[str, Callable[[int, int], bool]] = {
        "z": lambda left, right: left == right,
        "nz": lambda left, right: left != right,
        "c": lambda left, right: left >= right,
        "nc": lambda left, right: left < right,
        "m": lambda left, right: (left - right) & 0xFF >= 0x80,
        "p": lambda left, right: (left - right) & 0xFF < 0x80,
    }
    assert observed == [int(relations[condition](*pair)) for pair in COMPARISONS]


@pytest.mark.bug("BUG-001")
def test_countdown_loop_ends_at_zero(computer: Computer) -> None:
    """Count the iterations of a loop with dec and jnz.

    Args:
        computer: Design under test.
    """
    execution = execute(computer, write_countdown())
    assert read_pushes(execution, 1) == [LOOP_COUNT]


@pytest.mark.parametrize(
    "chain", [pytest.param(chain, id=str(chain), marks=mark_bugs(chain.bugs)) for chain in CHAINS]
)
def test_multi_byte_result(chains: Execution, chain: Chain) -> None:
    """Compare a calculation over two or three bytes with integer arithmetic.

    Args:
        chains: Results of all chains.
        chain: Calculation under test.
    """
    size = len(chain.mnemonics)
    total = calculate_chain(chain)
    observed = int.from_bytes(read_chain(chains, chain)[:size], "little")
    assert f"{observed:0{2 * size}X}" == f"{total % 256**size:0{2 * size}X}"


@pytest.mark.parametrize(
    "chain",
    [pytest.param(chain, id=str(chain), marks=mark_bugs(chain.carry_bugs)) for chain in CHAINS],
)
def test_multi_byte_carry(chains: Execution, chain: Chain) -> None:
    """Compare the final carry, which orders unsigned integers after a subtraction.

    Args:
        chains: Results of all chains.
        chain: Calculation under test.
    """
    total = calculate_chain(chain)
    is_subtraction = chain.mnemonics in (SUB, DEC, SUB_IMMEDIATE)
    has_carry = total >= 0 if is_subtraction else total >= 256 ** len(chain.mnemonics)
    assert (not read_chain(chains, chain)[-1] & NOT_CARRY) == has_carry


@pytest.mark.parametrize("fixture", ("execution", "preservation", "chains"))
def test_program_uses_the_bus_as_expected(request: pytest.FixtureRequest, fixture: str) -> None:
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
