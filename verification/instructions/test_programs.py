from pathlib import Path
from random import Random

import pytest

from verification.computer import Computer, KicadComputer
from verification.harness import STACK, dump_registers, execute, load_registers
from verification.instructions.test_control_flow import GROUPS
from verification.isa import (
    ARITHMETIC_REGISTERS,
    BYTE_REGISTERS,
    Program,
    Reference,
    operand_size,
    read_opcodes,
)

RESULTS = 0x4000
DATA = 0xA0E0
DATA_SIZE = 0x40
RANDOM_STACK = 0xE000
TRANSFER_KINDS = {mnemonic: kind for kind, group in GROUPS.items() for mnemonic in group}
CARRY_USERS = ("adc", "adci", "sbb", "sbbi", "icc", "dcb")
INSTRUCTION_COUNT = 40
BYTES = (0x00, 0x01, 0x7F, 0x80, 0xFF)
KICAD = ("schematic", "pcb")


def is_unaffected(mnemonic: str) -> bool:
    """Check that no known bug on any target changes the result of an instruction.

    Args:
        mnemonic: Canonical mnemonic.

    Returns:
        False for the flag register, zero conditions, shifts, carry inputs and byte pops.
    """
    name, *operands = mnemonic.split("-")
    return not (
        "fr" in operands
        or name in (*CARRY_USERS, "shl", "shr")
        or (name == "pop" and operands[0] in BYTE_REGISTERS)
        or (mnemonic in TRANSFER_KINDS and name.removesuffix("x")[1:] in ("z", "nz"))
    )


ALL_MNEMONICS = [name for name in read_opcodes() if name not in ("hlt", "inth")]
UNAFFECTED_MNEMONICS = [name for name in ALL_MNEMONICS if is_unaffected(name)]


def write_multiplication(left: int, right: int) -> Program:
    """Assemble a multiplication by repeated 16-bit addition.

    Args:
        left: First factor.
        right: Second factor from 1 to 128, which counts the loop.

    Returns:
        Program that stores the big-endian product at RESULTS.
    """
    program = Program()
    load_registers(program, ac=0, xh=0, yl=left, yh=right - 1)
    loop = program.emit("add-yl")
    skip = program.emit("jnc-[word]")
    program.emit("inc-xh")
    program.patch(skip, program.emit("dec-yh"))
    program.emit("jp-[word]", loop)
    program.emit("st-[word]-xh", RESULTS)
    program.emit("st-[word]-ac", RESULTS + 1)
    program.emit("hlt")
    return program


def write_memory_copy(source: int, data: bytes) -> Program:
    """Assemble a copy loop with one pointer that alternates between two pages.

    Args:
        source: Address of the data. The copy goes to the address 0x1000 higher.
        data: Bytes to copy.

    Returns:
        The finished program.
    """
    program = Program()
    program.place(source, data)
    program.emit("ldi-z-[word]", source)
    program.emit("ldi-yh-[byte]", len(data) - 1)
    loop = program.emit("ldx-yl")
    for operation, transfer in (("addi", "stx-yl"), ("subi", "inc-zl")):
        program.emit("mov-ac-zh")
        program.emit(f"{operation}-[byte]", 0x10)
        program.emit("mov-zh-ac")
        program.emit(transfer)
    skip = program.emit("jnc-[word]")
    program.emit("inc-zh")
    program.patch(skip, program.emit("dec-yh"))
    program.emit("jp-[word]", loop)
    program.emit("hlt")
    return program


def write_fibonacci(count: int) -> Program:
    """Assemble 16-bit Fibonacci additions of Z and Y.

    Args:
        count: Number of additions.

    Returns:
        Program that pushes every sum.
    """
    program = Program()
    program.emit("ldi-sp-[word]", STACK)
    program.emit("ldi-z-[word]", 0)
    program.emit("ldi-y-[word]", 1)
    for _ in range(count):
        program.emit("mov-ac-zl")
        program.emit("add-yl")
        program.emit("mov-xh-ac")
        program.emit("mov-ac-zh")
        program.emit("adc-yh")
        program.emit("mov-zl-yl")
        program.emit("mov-zh-yh")
        program.emit("mov-yl-xh")
        program.emit("mov-yh-ac")
        program.emit("push-y")
    program.emit("hlt")
    return program


def write_string_length(text: bytes) -> Program:
    """Assemble a subroutine that counts the bytes before a zero byte.

    Args:
        text: Characters without the terminator.

    Returns:
        Program that stores the length at RESULTS.
    """
    program = Program()
    program.place(DATA, text + b"\0")
    program.emit("ldi-sp-[word]", STACK)
    program.emit("ldi-z-[word]", DATA)
    call = program.emit("call-[word]")
    program.emit("st-[word]-xh", RESULTS)
    program.emit("hlt")
    program.patch(call, program.emit("ldi-xh-[byte]", 0))
    loop = program.emit("ldx-ac")
    program.emit("cmpi-[byte]", 0)
    program.emit("rz")
    program.emit("inc-xh")
    program.emit("inc-zl")
    program.emit("jmp-[word]", loop)
    return program


def emit_random_instruction(
    program: Program, reference: Reference, random: Random, mnemonic: str, target: int
) -> None:
    """Append an instruction with safe operands and execute it on the reference model.

    Pointers are loaded first, so that data accesses hit the data area, SP stays in the stack
    area and jumps lead to the target. The next instruction goes to wherever the model
    continues.

    Args:
        program: Program to extend.
        reference: Model that has executed the program so far.
        random: Source of the operands.
        mnemonic: Instruction to append.
        target: Unused program area for a jump, call or return.
    """
    kind = TRANSFER_KINDS.get(mnemonic)
    name = mnemonic.split("-")[0]
    data = DATA + random.randrange(DATA_SIZE)
    stack = RANDOM_STACK + random.randrange(0x100)
    word = target if kind else data if name in ("ld", "st") else random.randrange(0x10000)
    operands = {
        0: 0,
        1: random.choice((*BYTES, random.randrange(0x100))),
        2: stack if mnemonic == "ldi-sp-[word]" else word,
    }
    sequence = [(mnemonic, operands[operand_size(mnemonic)])]
    if kind in ("jumpx", "return"):
        sequence.insert(0, ("ldi-z-[word]", target))
    if kind == "return":
        sequence.insert(1, ("push-z", 0))
    if name in ("ldx", "stx"):
        sequence.insert(0, ("ldi-z-[word]", data))
    if mnemonic == "mov-sp-z":
        sequence.insert(0, ("ldi-z-[word]", stack))
    for instruction, operand in sequence:
        start = program.emit(instruction, operand)
        reference.memory[start : program.address] = program.memory[start : program.address]
        reference.step()
    program.address = reference.pc


def write_random_program(seed: int, mnemonics: list[str]) -> Program:
    """Assemble a random program along the path that the reference model takes.

    Every other byte of the program area is hlt, so a wrong branch stops the CPU. Instructions
    that would use an unspecified carry flag are left out.

    Args:
        seed: Seed of the random generator.
        mnemonics: Instructions to choose from.

    Returns:
        Program that dumps the registers, without the flags if no instruction may read them.
    """
    random = Random(seed)
    program = Program()
    program.place(0, bytes([program.opcodes["hlt"]]) * 0x8000)
    program.place(DATA, random.randbytes(DATA_SIZE))
    program.place(RANDOM_STACK - 0x200, random.randbytes(0x500))
    reference = Reference(program.memory)
    targets = [0x200 * i + random.randrange(0x100) for i in range(1, 0x40)]
    random.shuffle(targets)
    setup = [("ldi-sp-[word]", RANDOM_STACK + 0x80), ("addi-[byte]", 0x35)]
    setup[1:1] = [(f"ldi-{name}-[byte]", random.randrange(0x100)) for name in ARITHMETIC_REGISTERS]
    for mnemonic, operand in setup:
        program.emit(mnemonic, operand)
    reference.memory[: program.address] = program.memory[: program.address]
    for _ in setup:
        reference.step()
    for _ in range(INSTRUCTION_COUNT):
        candidates = [
            mnemonic
            for mnemonic in mnemonics
            if not reference.unknown_flags
            or not (reference.uses_carry(mnemonic.split("-")[0]) or mnemonic.endswith("-fr"))
        ]
        emit_random_instruction(
            program, reference, random, random.choice(candidates), targets.pop()
        )
    if mnemonics is ALL_MNEMONICS:
        dump_registers(program, RESULTS)
    else:
        for i, register in enumerate(ARITHMETIC_REGISTERS):
            program.emit(f"st-[word]-{register}", RESULTS + i)
    program.emit("hlt")
    return program


def check_random_program(computer: Computer, seed: int, mnemonics: list[str]) -> None:
    """Compare all memory writes of a random program with the reference model.

    Args:
        computer: Design under test.
        seed: Seed of the program.
        mnemonics: Instructions to choose from.
    """
    execution = execute(computer, write_random_program(seed, mnemonics))
    expected = execution.reference.writes
    masks = [mask for _, _, mask in expected]
    observed = [
        (address, value if value is None else value & mask)
        for (address, value), mask in zip(execution.run.writes, masks)
    ]
    assert observed == [(address, value & mask) for address, value, mask in expected]
    assert len(execution.run.writes) == len(expected)
    assert execution.run.is_halted
    assert not execution.run.contentions


@pytest.fixture(
    scope="module",
    params=[
        "low",
        pytest.param("high", marks=pytest.mark.target("schematic"), id="high-schematic"),
        pytest.param("high", marks=pytest.mark.target("pcb"), id="high-pcb"),
    ],
)
def leveled_computer(
    request: pytest.FixtureRequest, computer: Computer, target: str, netlists: Path
) -> Computer:
    """Select the level that undriven inputs read, which exists only on KiCad targets.

    Args:
        request: Pytest request with the parameter.
        computer: Design under test.
        target: Design under test.
        netlists: Directory with schematic exports.
    """
    if request.param == "low":
        return computer
    return KicadComputer(target, netlists, floating_level=True)


@pytest.mark.parametrize(("left", "right"), ((201, 6), (255, 3), (7, 1)))
def test_multiplication(leveled_computer: Computer, left: int, right: int) -> None:
    """Compare the 16-bit product.

    Args:
        leveled_computer: Design under test.
        left: First factor.
        right: Second factor.
    """
    run = execute(leveled_computer, write_multiplication(left, right)).run
    assert run.is_halted
    assert int.from_bytes(run.memory[RESULTS : RESULTS + 2]) == left * right


def test_memory_copy(leveled_computer: Computer) -> None:
    """Copy bytes across a page border.

    Args:
        leveled_computer: CPU whose undriven nodes read as the given level.
    """
    data = bytes([0x5A, 0x00, 0xFF, 0x81, 0x7E])
    run = execute(leveled_computer, write_memory_copy(0x80FD, data)).run
    assert run.is_halted
    assert run.writes == [(0x90FD + i, byte) for i, byte in enumerate(data)]
    assert run.memory[0x80FD : 0x80FD + len(data)] == data


@pytest.mark.bug("BUG-006", targets=KICAD)
def test_fibonacci(leveled_computer: Computer) -> None:
    """Compare the pushed sums, whose low bytes carry into the high bytes from 377 on.

    Args:
        leveled_computer: CPU whose undriven nodes read as the given level.
    """
    numbers = [1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233, 377, 610, 987, 1597]
    run = execute(leveled_computer, write_fibonacci(len(numbers))).run
    observed = run.memory[STACK - 2 * len(numbers) + 1 : STACK + 1]
    assert run.is_halted
    assert observed == b"".join(number.to_bytes(2) for number in reversed(numbers))


@pytest.mark.bug("BUG-001")
@pytest.mark.parametrize("text", (b"", b"CPU8"), ids=("empty", "text"))
def test_string_length(leveled_computer: Computer, text: bytes) -> None:
    """Compare the number of characters before the terminator.

    Args:
        leveled_computer: Design under test.
        text: Characters in memory.
    """
    run = execute(leveled_computer, write_string_length(text)).run
    assert run.is_halted
    assert run.memory[RESULTS] == len(text)


@pytest.mark.parametrize("seed", range(5))
def test_random_program_without_affected_instructions(
    leveled_computer: Computer, seed: int
) -> None:
    """Execute random instructions that no known bug changes.

    Args:
        leveled_computer: Design under test.
        seed: Seed of the program.
    """
    check_random_program(leveled_computer, seed, UNAFFECTED_MNEMONICS)


@pytest.mark.bug("BUG-010", "BUG-011")
@pytest.mark.bug("BUG-001", "BUG-006", targets=KICAD)
@pytest.mark.bug("BUG-015", "BUG-018", targets=("logisim",))
@pytest.mark.parametrize("seed", range(5))
def test_random_program_with_all_instructions(computer: Computer, seed: int) -> None:
    """Execute random instructions of the complete set.

    Args:
        computer: Design under test.
        seed: Seed of the program.
    """
    check_random_program(computer, seed, ALL_MNEMONICS)
