import pytest

from verification.computer import Computer
from verification.harness import DUMP_SIZE, STACK, Execution, dump_registers, execute
from verification.instructions.test_data_movement import (
    VALUES,
    load_state,
    mark_flag_load,
    read_words,
    start_program,
    store_pair,
)
from verification.isa import ARITHMETIC_REGISTERS, BYTE_REGISTERS, WORD_REGISTERS, Program

MAIN = 0x2100
RESULTS = 0x9000
POINTERS = 0x9400
DUMPS = 0x9800
WORDS = {"x": 0x2D11, "y": 0x874B, "z": 0xB45A}
POPPED_WORDS = (0x01FE, 0x807F, 0xA55A)
WALKING_POINTERS = tuple(pointer for i in range(16) for pointer in (1 << i, 0xFFFF ^ 1 << i))
BORDERS = (0x0010, 0x0100, 0x1000, 0x8000, 0x0000)
STACK_POINTERS = {
    f"{mnemonic} {pointer:04X}": (mnemonic, pointer)
    for border in BORDERS
    for mnemonic, pointer in (
        ("push-ac", border),
        ("push-x", border),
        ("push-x", (border + 1) & 0xFFFF),
        ("pop-x", (border - 1) & 0xFFFF),
        ("pop-x", (border - 2) & 0xFFFF),
    )
}
BYTE_POINTERS = tuple((border - 1) & 0xFFFF for border in BORDERS)
FIXTURES = ("pushes", "byte_pops", "word_pops", "pointer_walk", "borders", "round_trip")


def store_stack_pointer(program: Program, address: int) -> None:
    """Store SP in big-endian order, which overwrites Z.

    Args:
        program: Program to extend.
        address: Address of the high byte.
    """
    program.emit("mov-z-sp")
    store_pair(program, "z", address)


def read_stack_pointers(execution: Execution, index: int) -> tuple[int, int]:
    """Read one stored stack pointer.

    Args:
        execution: Results of a program that filled POINTERS.
        index: Position in POINTERS.

    Returns:
        Observed and expected SP.
    """
    address = POINTERS + 2 * index
    return (
        read_words(execution.run.memory, address, 1)[0],
        read_words(execution.reference.memory, address, 1)[0],
    )


def write_pushes() -> Program:
    """Assemble one push of every register onto a continuous stack.

    Returns:
        Program that dumps all registers and stores SP after the pushes.
    """
    program = start_program(MAIN)
    load_state(program, VALUES)
    program.emit("ldi-sp-[word]", STACK)
    for register in (*BYTE_REGISTERS, *WORD_REGISTERS, "pc"):
        program.emit(f"push-{register}")
    dump_registers(program, DUMPS)
    store_stack_pointer(program, POINTERS)
    program.emit("hlt")
    return program


def write_byte_pops() -> Program:
    """Assemble one pop of every byte register except FR, each from its own stack.

    Returns:
        Program that dumps all registers and stores SP after each pop.
    """
    program = start_program(MAIN)
    for i, register in enumerate(ARITHMETIC_REGISTERS):
        program.place(STACK + 4 * i, bytes([0xF0 + i, 0x35 + 0x17 * i, 0xE0 + i]))
        load_state(program, VALUES)
        program.emit("ldi-sp-[word]", STACK + 4 * i)
        program.emit(f"pop-{register}")
        dump_registers(program, DUMPS + i * DUMP_SIZE)
        store_stack_pointer(program, POINTERS + 2 * i)
    program.emit("hlt")
    return program


def write_word_pops() -> Program:
    """Assemble pops of every word register from a continuous stack.

    Returns:
        Program that dumps all registers and stores SP after each pop.
    """
    program = start_program(MAIN)
    program.place(STACK + 1, b"".join(word.to_bytes(2) for word in POPPED_WORDS))
    program.emit("ldi-sp-[word]", STACK)
    for i, register in enumerate(WORD_REGISTERS):
        load_state(program, VALUES)
        program.emit(f"pop-{register}")
        dump_registers(program, DUMPS + i * DUMP_SIZE)
        store_stack_pointer(program, POINTERS + 2 * i)
    program.emit("hlt")
    return program


def write_pointer_walk() -> Program:
    """Assemble pushes to addresses that differ from 0x0000 or 0xFFFF in one bit.

    Returns:
        Program that pushes AC and stores nothing else.
    """
    program = start_program(MAIN)
    program.emit("ldi-ac-[byte]", 0xA6)
    for pointer in WALKING_POINTERS:
        program.emit("ldi-sp-[word]", pointer)
        program.emit("push-ac")
    program.emit("hlt")
    return program


def write_borders() -> Program:
    """Assemble pushes and word pops that carry or borrow through the nibbles of SP.

    Returns:
        Program that stores the popped word and SP after each instruction.
    """
    program = start_program(MAIN)
    for i, (mnemonic, pointer) in enumerate(STACK_POINTERS.values()):
        program.emit("ldi-x-[word]", 0x3C91 + 0x0107 * i)
        program.emit("ldi-sp-[word]", pointer)
        program.emit(mnemonic)
        store_pair(program, "x", RESULTS + 2 * i)
        store_stack_pointer(program, POINTERS + 2 * i)
    program.emit("hlt")
    return program


def write_byte_pops_at_borders() -> Program:
    """Assemble byte pops whose first increment of SP carries through its nibbles.

    Returns:
        Program that stores the popped bytes at RESULTS and SP at POINTERS.
    """
    program = start_program(MAIN)
    for i, pointer in enumerate(BYTE_POINTERS):
        address = (pointer + 1) & 0xFFFF
        if address:
            program.place(address, bytes([0x6B + 9 * i]))
        program.emit("ldi-sp-[word]", pointer)
        program.emit("pop-ac")
        program.emit("st-[word]-ac", RESULTS + i)
        store_stack_pointer(program, POINTERS + 2 * i)
    program.emit("hlt")
    return program


def write_round_trip() -> Program:
    """Assemble nested pushes and pops that exchange word registers.

    Returns:
        Program that dumps all registers and stores SP after the last pop.
    """
    program = start_program(MAIN)
    load_state(program, VALUES)
    program.emit("ldi-sp-[word]", STACK)
    for mnemonic in ("push-x", "push-y", "pop-x", "push-z", "pop-y", "pop-z"):
        program.emit(mnemonic)
    dump_registers(program, DUMPS)
    store_stack_pointer(program, POINTERS)
    program.emit("hlt")
    return program


def write_flag_pop(value: int) -> Program:
    """Assemble one pop of FR after an addition has set sign and inverted carry.

    Args:
        value: Byte on the stack.

    Returns:
        Program that dumps all registers and stores SP after the pop.
    """
    program = start_program(MAIN)
    program.place(STACK + 1, bytes([value]))
    load_state(program, VALUES)
    program.emit("ldi-sp-[word]", STACK)
    program.emit("pop-fr")
    dump_registers(program, DUMPS)
    store_stack_pointer(program, POINTERS)
    program.emit("hlt")
    return program


def write_subroutine(register: str) -> Program:
    """Assemble a subroutine that saves a register, overwrites it and restores it.

    Args:
        register: Byte or word register.

    Returns:
        Program that dumps all registers after the return, and stops at 0 without the dump when
        the return address is wrong.
    """
    program = start_program(MAIN)
    load_state(program, VALUES)
    program.emit("ldi-sp-[word]", STACK)
    call = program.emit("call-[word]")
    dump_registers(program, DUMPS)
    program.emit("hlt")
    program.patch(call, program.address)
    program.emit(f"push-{register}")
    if register in WORD_REGISTERS:
        program.emit(f"ldi-{register}-[word]", 0xC33C)
    else:
        program.emit(f"ldi-{register}-[byte]", 0x3C)
    program.emit(f"pop-{register}")
    program.emit("ret")
    program.place(0, bytes([program.opcodes["jmp-[word]"]]) + MAIN.to_bytes(2))
    program.place(STACK + 1, bytes(3))
    return program


@pytest.fixture(scope="module")
def pushes(computer: Computer) -> Execution:
    """Run the pushes of every register.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_pushes())


@pytest.fixture(scope="module")
def byte_pops(computer: Computer) -> Execution:
    """Run the pops of the byte registers.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_byte_pops())


@pytest.fixture(scope="module")
def word_pops(computer: Computer) -> Execution:
    """Run the pops of the word registers.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_word_pops())


@pytest.fixture(scope="module")
def pointer_walk(computer: Computer) -> Execution:
    """Run the pushes over all address lines.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_pointer_walk())


@pytest.fixture(scope="module")
def borders(computer: Computer) -> Execution:
    """Run the pushes and word pops at page borders.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_borders())


@pytest.fixture(scope="module")
def byte_pops_at_borders(computer: Computer) -> Execution:
    """Run the byte pops at page borders.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_byte_pops_at_borders())


@pytest.fixture(scope="module")
def round_trip(computer: Computer) -> Execution:
    """Run the nested pushes and pops.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_round_trip())


@pytest.mark.parametrize("register", BYTE_REGISTERS)
def test_push_writes_one_byte_at_the_stack_pointer(pushes: Execution, register: str) -> None:
    """Find each byte one address below the previous one.

    Args:
        pushes: Results of the pushes.
        register: Register that was pushed.
    """
    index = BYTE_REGISTERS.index(register)
    assert pushes.run.writes[index] == (STACK - index, VALUES[register])


@pytest.mark.parametrize("register", WORD_REGISTERS)
def test_push_writes_a_word_low_byte_first(pushes: Execution, register: str) -> None:
    """Check that the word lies in memory in big-endian order.

    Args:
        pushes: Results of the pushes.
        register: Word register that was pushed.
    """
    index = len(BYTE_REGISTERS) + 2 * list(WORD_REGISTERS).index(register)
    high, low = WORDS[register].to_bytes(2)
    assert pushes.run.writes[index : index + 2] == [
        (STACK - index, low),
        (STACK - index - 1, high),
    ]


def test_push_pc_stores_the_address_of_the_next_instruction(pushes: Execution) -> None:
    """Compare the pushed word with the position of push-pc in the program.

    Args:
        pushes: Execution of the push sequence.
    """
    program = write_pushes()
    address = program.memory.index(program.opcodes["push-pc"], MAIN + 20) + 1
    index = len(BYTE_REGISTERS) + 2 * len(WORD_REGISTERS)
    assert pushes.run.writes[index : index + 2] == [
        (STACK - index, address & 0xFF),
        (STACK - index - 1, address >> 8),
    ]


def test_push_changes_no_register(pushes: Execution) -> None:
    """Compare all registers and flags after the pushes.

    Args:
        pushes: Execution of the push sequence.
    """
    observed, _ = pushes.read_dump(DUMPS)
    assert observed == VALUES


def test_pushes_decrement_the_stack_pointer_once_per_byte(pushes: Execution) -> None:
    """Compare SP after 7 bytes and 4 words.

    Args:
        pushes: Execution of the push sequence.
    """
    observed, _ = read_stack_pointers(pushes, 0)
    assert observed == STACK - 15


@pytest.mark.parametrize("register", ARITHMETIC_REGISTERS)
def test_pop_reads_the_byte_above_the_stack_pointer(byte_pops: Execution, register: str) -> None:
    """Compare the popped byte and all other registers.

    Args:
        byte_pops: Results of the pops.
        register: Destination.
    """
    index = ARITHMETIC_REGISTERS.index(register)
    observed, _ = byte_pops.read_dump(DUMPS + index * DUMP_SIZE)
    assert observed == VALUES | {register: 0x35 + 0x17 * index}


@pytest.mark.bug("BUG-010")
@pytest.mark.parametrize("register", ARITHMETIC_REGISTERS)
def test_byte_pop_increments_the_stack_pointer_once(byte_pops: Execution, register: str) -> None:
    """Compare SP after one byte pop.

    Args:
        byte_pops: Results of the pops.
        register: Destination.
    """
    index = ARITHMETIC_REGISTERS.index(register)
    observed, _ = read_stack_pointers(byte_pops, index)
    assert observed == STACK + 4 * index + 1


@pytest.mark.parametrize("register", WORD_REGISTERS)
def test_pop_reads_a_big_endian_word(word_pops: Execution, register: str) -> None:
    """Compare the popped word and all other registers.

    Args:
        word_pops: Results of the pops.
        register: Destination.
    """
    index = list(WORD_REGISTERS).index(register)
    high, low = WORD_REGISTERS[register]
    popped = dict(zip((high, low), POPPED_WORDS[index].to_bytes(2)))
    observed, _ = word_pops.read_dump(DUMPS + index * DUMP_SIZE)
    assert observed == VALUES | popped


def test_word_pops_increment_the_stack_pointer_twice(word_pops: Execution) -> None:
    """Compare SP after each of three word pops.

    Args:
        word_pops: Execution of the word pops.
    """
    observed = [read_stack_pointers(word_pops, i)[0] for i in range(len(POPPED_WORDS))]
    assert observed == [STACK + 2, STACK + 4, STACK + 6]


@pytest.mark.parametrize(
    "value", [pytest.param(v, marks=mark_flag_load(v), id=f"{v:02X}") for v in (0x00, 0x80, 0x1F)]
)
def test_pop_loads_the_flag_register(computer: Computer, value: int) -> None:
    """Compare all registers after a pop of FR.

    Args:
        computer: Design under test.
        value: Byte on the stack.
    """
    observed, _ = execute(computer, write_flag_pop(value)).read_dump(DUMPS)
    assert observed == VALUES | {"fr": value}


@pytest.mark.bug("BUG-010")
def test_pop_of_flags_increments_the_stack_pointer_once(computer: Computer) -> None:
    """Compare SP after a pop of FR with a value that Logisim loads correctly.

    Args:
        computer: Design under test.
    """
    observed, _ = read_stack_pointers(execute(computer, write_flag_pop(0x00)), 0)
    assert observed == STACK + 1


def test_push_reaches_every_address_line(pointer_walk: Execution) -> None:
    """Push through walking ones and walking zeros in SP.

    Args:
        pointer_walk: Execution of the pointer walk.
    """
    assert pointer_walk.run.writes == [(pointer, 0xA6) for pointer in WALKING_POINTERS]


@pytest.mark.parametrize("case", STACK_POINTERS)
def test_stack_pointer_crosses_page_borders(borders: Execution, case: str) -> None:
    """Compare SP and the popped or kept word, including the step between 0x0000 and 0xFFFF.

    Args:
        borders: Results at the borders.
        case: Key of STACK_POINTERS.
    """
    index = list(STACK_POINTERS).index(case)
    mnemonic, pointer = STACK_POINTERS[case]
    change = {"push-ac": -1, "push-x": -2, "pop-x": 2}[mnemonic]
    address = RESULTS + 2 * index
    observed, _ = read_stack_pointers(borders, index)
    assert observed == (pointer + change) & 0xFFFF
    assert read_words(borders.run.memory, address, 1) == read_words(
        borders.reference.memory, address, 1
    )


def test_byte_pop_reads_across_page_borders(byte_pops_at_borders: Execution) -> None:
    """Compare bytes popped from 0x0010, 0x0100, 0x1000, 0x8000 and 0x0000.

    Args:
        byte_pops_at_borders: Execution of byte pops at page borders.
    """
    observed = list(byte_pops_at_borders.run.memory[RESULTS : RESULTS + len(BORDERS)])
    entry = write_byte_pops_at_borders().memory[0]
    assert observed == [0x6B, 0x74, 0x7D, 0x86, entry]


@pytest.mark.bug("BUG-010")
def test_byte_pop_stops_at_page_borders(byte_pops_at_borders: Execution) -> None:
    """Compare SP after byte pops from the first address of a page.

    Args:
        byte_pops_at_borders: Execution of byte pops at page borders.
    """
    observed = [read_stack_pointers(byte_pops_at_borders, i)[0] for i in range(len(BORDERS))]
    assert observed == list(BORDERS)


def test_nested_word_pushes_and_pops_exchange_registers(round_trip: Execution) -> None:
    """Move Y to X, Z to Y and X to Z through the stack, and return SP to its start.

    Args:
        round_trip: Execution of the round trip.
    """
    observed, _ = round_trip.read_dump(DUMPS)
    words = {
        name: observed[high] << 8 | observed[low] for name, (high, low) in WORD_REGISTERS.items()
    }
    assert words == {"x": WORDS["y"], "y": WORDS["z"], "z": WORDS["x"]}
    assert observed["fr"] == VALUES["fr"]
    assert read_stack_pointers(round_trip, 0)[0] == STACK


@pytest.mark.parametrize(
    "register",
    [
        *WORD_REGISTERS,
        *(pytest.param(name, marks=pytest.mark.bug("BUG-010")) for name in ARITHMETIC_REGISTERS),
    ],
)
def test_subroutine_can_save_a_register(computer: Computer, register: str) -> None:
    """Return from a subroutine that pushes, overwrites and pops a register.

    Args:
        computer: Design under test.
        register: Register that the subroutine saves.
    """
    execution = execute(computer, write_subroutine(register))
    observed, _ = execution.read_dump(DUMPS)
    assert execution.run.is_halted
    assert observed == VALUES


@pytest.mark.parametrize("fixture", FIXTURES)
def test_stack_program_accesses_only_the_expected_addresses(
    request: pytest.FixtureRequest, fixture: str
) -> None:
    """Compare the addresses of all writes and check that no node has two drivers.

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
