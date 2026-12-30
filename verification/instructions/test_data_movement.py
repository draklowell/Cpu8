import pytest

from verification.computer import Computer
from verification.harness import (
    DUMP_SIZE,
    Execution,
    dump_registers,
    execute,
    load_registers,
)
from verification.isa import ARITHMETIC_REGISTERS, BYTE_REGISTERS, WORD_REGISTERS, Program

MAIN = 0x0200
WALK_MAIN = 0x2100
SLOTS = 0x9000
SCRATCH = 0xA000
SOURCES = 0xB000
RETURN_JUMP = 0x0003
BYTE_PATTERNS = (0x00, 0xFF, *(1 << i for i in range(8)))
WORD_PATTERNS = (0x0000, 0xFFFF, *(0x100 << i | 0x80 >> i for i in range(8)))
WORD_DESTINATIONS = ("x", "y", "z", "sp")
POINTER_REGISTERS = ("ac", "xh", "yl", "yh")
FLAG_ADDITIONS = {
    0x00: (0x02, 0xFF),
    0x20: (0x81, 0xFF),
    0x40: (0x01, 0x00),
    0x60: (0x80, 0x00),
    0x80: (0x01, 0xFF),
    0xC0: (0x00, 0x00),
}
VALUES = dict(zip(BYTE_REGISTERS, (0x11, 0x2D, 0x4B, 0x87, 0x60, 0x5A, 0xB4)))
COMPLEMENTS = {name: value ^ 0xFF for name, value in VALUES.items()} | {"fr": 0x20}
BYTE_MOVES = [
    (destination, source)
    for destination in ARITHMETIC_REGISTERS
    for source in BYTE_REGISTERS
    if destination != source
]
FLAG_LOADS = (
    "ldi-fr-[byte]",
    "ld-fr-[word]",
    "ldx-fr",
    *(f"mov-fr-{source}" for source in ARITHMETIC_REGISTERS),
)
WALKING_ADDRESSES = (0x0000, 0xFFFF) + tuple(
    address for i in range(16) for address in (1 << i, 0xFFFF ^ 1 << i)
)
BORDERS = (0x0010, 0x0100, 0x1000, 0x8000, 0x0000)
POINTERS = WORD_PATTERNS[2:]
PROGRAM_COUNTERS = (0x000F, 0x00FF, 0x0FFF, 0x7FFF, 0xFFFA, 0x5A59, 0xA5A4)
GROUPS = {
    **{
        f"load {name}": [f"ldi-{name}-[byte]", f"ld-{name}-[word]"]
        + ([f"ldx-{name}"] if name in POINTER_REGISTERS else [])
        for name in ARITHMETIC_REGISTERS
    },
    "st": [f"st-[word]-{name}" for name in BYTE_REGISTERS],
    "stx": [f"stx-{name}" for name in (*POINTER_REGISTERS, "fr")],
    "load sp": ["mov-sp-z", "ldi-sp-[word]"],
    "ldi x": ["ldi-x-[word]"],
    "ldi y": ["ldi-y-[word]"],
    "load z": ["mov-z-sp", "mov-z-pc", "ldi-z-[word]"],
}
FIXTURES = (
    "immediates",
    "byte_moves",
    "word_moves",
    "address_walk",
    "memory_access",
    "preservation",
)


def start_program(main: int = MAIN) -> Program:
    """Begin a program whose entry point jumps to a free memory area.

    Args:
        main: Address of the instructions that follow the jump.

    Returns:
        Program positioned at the main address.
    """
    program = Program()
    program.emit("jmp-[word]", main)
    program.address = main
    return program


def set_flags(program: Program, flags: int) -> None:
    """Set the flags with an addition, which also changes AC.

    Args:
        program: Program to extend.
        flags: Key of FLAG_ADDITIONS.
    """
    left, right = FLAG_ADDITIONS[flags]
    program.emit("ldi-ac-[byte]", left)
    program.emit("addi-[byte]", right)


def load_state(program: Program, values: dict[str, int]) -> None:
    """Load all byte registers without moving a byte from the bus to FR.

    Args:
        program: Program to extend.
        values: Value of every byte register. The flags must be a key of FLAG_ADDITIONS.
    """
    set_flags(program, values["fr"])
    load_registers(program, **{name: values[name] for name in ARITHMETIC_REGISTERS})


def mark_flag_load(value: int) -> list[pytest.MarkDecorator]:
    """Select the Logisim bugs that a load of FR from the bus triggers.

    Args:
        value: Byte that is loaded.

    Returns:
        One marker for the flags and one for the unused bits, when any of these bits is set.
    """
    bugs = {"BUG-018": 0xE0, "BUG-015": 0x1F}
    return [pytest.mark.bug(bug) for bug, mask in bugs.items() if value & mask]


def store_pair(program: Program, name: str, address: int) -> None:
    """Store a word register in big-endian order with two byte stores.

    Args:
        program: Program to extend.
        name: Word register, except sp.
        address: Address of the high byte.
    """
    high, low = WORD_REGISTERS[name]
    program.emit(f"st-[word]-{high}", address)
    program.emit(f"st-[word]-{low}", address + 1)


def read_words(memory: bytearray, address: int, count: int) -> list[int]:
    """Read consecutive big-endian words.

    Args:
        memory: Memory after a run.
        address: Address of the first high byte.
        count: Number of words.

    Returns:
        The words in address order.
    """
    return [
        int.from_bytes(memory[start : start + 2])
        for start in range(address, address + 2 * count, 2)
    ]


def write_immediates() -> Program:
    """Assemble immediate loads of every pattern into every register.

    Returns:
        Program with one row of results per register.
    """
    program = start_program()
    for row, register in enumerate(ARITHMETIC_REGISTERS):
        for i, value in enumerate(BYTE_PATTERNS):
            program.emit(f"ldi-{register}-[byte]", value)
            program.emit(f"st-[word]-{register}", SLOTS + row * 0x20 + i)
    for row, register in enumerate(WORD_DESTINATIONS):
        for i, value in enumerate(WORD_PATTERNS):
            program.emit(f"ldi-{register}-[word]", value)
            if register == "sp":
                program.emit("mov-z-sp")
            result = "z" if register == "sp" else register
            store_pair(program, result, SLOTS + 0x100 + row * 0x20 + 2 * i)
    program.emit("hlt")
    return program


def write_byte_moves() -> Program:
    """Assemble the byte moves to all registers except FR, first and with complemented values.

    Returns:
        Program that stores each destination and dumps all registers after each group of moves
        with the same destination.
    """
    program = start_program()
    for row, values in enumerate((VALUES, COMPLEMENTS)):
        load_state(program, values)
        for i, (destination, source) in enumerate(BYTE_MOVES):
            program.emit(f"mov-{destination}-{source}")
            program.emit(f"st-[word]-{destination}", SLOTS + row * 0x80 + i)
            if i % 6 == 5:
                if row == 0:
                    dump_registers(program, SCRATCH + i // 6 * DUMP_SIZE)
                program.emit(f"ldi-{destination}-[byte]", values[destination])
    program.emit("hlt")
    return program


def write_word_moves() -> Program:
    """Assemble moves between Z, SP and PC.

    Returns:
        Program that stores Z after a round trip through SP and after reads of PC.
    """
    program = start_program()
    for i, value in enumerate(WORD_PATTERNS):
        program.emit("ldi-z-[word]", value)
        program.emit("mov-sp-z")
        program.emit("ldi-z-[word]", value ^ 0xFFFF)
        program.emit("mov-z-sp")
        store_pair(program, "z", SLOTS + 2 * i)
    for i, address in enumerate(PROGRAM_COUNTERS):
        jump = program.emit("jmp-[word]", address)
        remote = Program(address)
        remote.emit("mov-z-pc")
        remote.emit("jmp-[word]", jump + 3)
        program.place(address, bytes(remote.memory[address : address + 4]))
        store_pair(program, "z", SLOTS + 0x40 + 2 * i)
    program.emit("hlt")
    return program


def write_address_walk() -> Program:
    """Assemble copies between addresses that differ from 0x0000 or 0xFFFF in one bit.

    Each byte is stored at the address that was read before it, so no unread byte is lost.

    Returns:
        Program with a distinct byte at every address.
    """
    program = start_program(WALK_MAIN)
    for i, address in enumerate(WALKING_ADDRESSES):
        if address > 2:
            program.place(address, bytes([0xC0 ^ i * 5]))
    for source, destination in zip(WALKING_ADDRESSES, (SLOTS, *WALKING_ADDRESSES)):
        program.emit("ld-ac-[word]", source)
        program.emit("st-[word]-ac", destination)
    program.emit("hlt")
    return program


def write_memory_access() -> Program:
    """Assemble absolute and indirect loads and stores of all registers except FR.

    Every register transfers a byte and its complement. A second part stores and loads at
    addresses that need every bit of Z.

    Returns:
        Program that copies SOURCES to SLOTS byte by byte.
    """
    program = start_program(WALK_MAIN)
    data = bytes(0x31 + 7 * i for i in range(10))
    program.place(SOURCES, data + bytes(value ^ 0xFF for value in data))
    for i, register in enumerate((*ARITHMETIC_REGISTERS, *POINTER_REGISTERS) * 2):
        if i % 10 < 6:
            program.emit(f"ld-{register}-[word]", SOURCES + i)
            program.emit(f"st-[word]-{register}", SLOTS + i)
        else:
            program.emit("ldi-z-[word]", SOURCES + i)
            program.emit(f"ldx-{register}")
            program.emit("ldi-z-[word]", SLOTS + i)
            program.emit(f"stx-{register}")
    for i, address in enumerate(POINTERS):
        program.place(address, bytes([0x91 + 6 * i]))
        program.emit("ldi-z-[word]", address)
        program.emit("ldx-ac")
        program.emit("st-[word]-ac", SLOTS + 0x20 + i)
        program.emit("ldi-ac-[byte]", 0x6E - 6 * i)
        program.emit("stx-ac")
    program.emit("hlt")
    return program


def write_straddles(distance: int) -> Program:
    """Assemble word loads that start a given distance before every page border.

    The entry jump at address 0 supplies the operands of the loads that wrap around. Its operand
    bytes also are harmless instructions, and a jmpx behind it returns to the program. With a
    distance of 3 the last instruction ends at 0xFFFF and the CPU continues with hlt at 0.

    Args:
        distance: Number of bytes from the opcode to the border, from 1 to 3.

    Returns:
        Program that stores one loaded word per border.
    """
    program = start_program()
    program.memory[RETURN_JUMP] = program.opcodes["jmpx"]
    for i, border in enumerate(BORDERS):
        load = (border - distance) & 0xFFFF
        code = bytes([program.opcodes["ldi-x-[word]"], 0x81 + i, 0x1E + 0x11 * i])
        if border:
            program.place(load, code + bytes([program.opcodes["jmpx"]]))
        elif distance < 3:
            program.place(load, code[:distance])
        else:
            program.emit("ldi-ac-[byte]", program.opcodes["hlt"])
            program.emit("st-[word]-ac", 0)
            program.emit("jmp-[word]", load)
            program.address = load
            program.emit("st-[word]-ac", SLOTS + 2 * i)
            return program
        program.emit("ldi-z-[word]", program.address + 6)
        program.emit("jmp-[word]", load)
        store_pair(program, "x", SLOTS + 2 * i)
    program.emit("hlt")
    return program


def write_preservation() -> Program:
    """Assemble one register dump after each kind of data movement.

    Returns:
        Program with one dump per entry of GROUPS.
    """
    program = start_program()
    load_state(program, VALUES)
    program.place(0xB45A, b"\x3c")
    program.place(SOURCES, b"\x69")
    for i, group in enumerate(GROUPS.values()):
        for mnemonic in group:
            operand = {"[byte]": 0x96, "[word]": SOURCES}.get(mnemonic.split("-")[-1], SCRATCH)
            program.emit(mnemonic, operand if "[" in mnemonic else 0)
        dump_registers(program, SLOTS + i * DUMP_SIZE)
        load_registers(program, **{name: VALUES[name] for name in find_changed(group)})
    program.emit("hlt")
    return program


def write_flag_load(mnemonic: str, value: int) -> Program:
    """Assemble one load of FR from the bus after an addition has set sign and inverted carry.

    Args:
        mnemonic: Item of FLAG_LOADS.
        value: Byte to load.

    Returns:
        Program that dumps all registers after the load.
    """
    program = start_program()
    load_state(program, VALUES)
    source = mnemonic.split("-")[-1]
    if source in ARITHMETIC_REGISTERS:
        program.emit(f"ldi-{source}-[byte]", value)
    program.place(VALUES["zh"] << 8 | VALUES["zl"], bytes([value]))
    program.place(SOURCES, bytes([value]))
    program.emit(mnemonic, value if source == "[byte]" else SOURCES if source == "[word]" else 0)
    dump_registers(program, SLOTS)
    program.emit("hlt")
    return program


def write_flag_reads(value: int) -> Program:
    """Assemble every instruction that copies FR to another register or to memory.

    Args:
        value: Byte that ldi loads into FR.

    Returns:
        Program that stores the byte once per instruction, starting at SLOTS.
    """
    program = start_program()
    program.emit("ldi-fr-[byte]", value)
    for i, register in enumerate(ARITHMETIC_REGISTERS):
        program.emit(f"mov-{register}-fr")
        program.emit(f"st-[word]-{register}", SLOTS + i)
    program.emit("st-[word]-fr", SLOTS + 6)
    program.emit("ldi-z-[word]", SLOTS + 7)
    program.emit("stx-fr")
    program.emit("hlt")
    return program


def find_changed(group: list[str]) -> list[str]:
    """Name the byte registers that a group of instructions may change.

    Args:
        group: Canonical mnemonics of data movement instructions.

    Returns:
        Byte registers in alphabetical order, without sp.
    """
    destinations = {
        mnemonic.split("-")[1] for mnemonic in group if not mnemonic.startswith("st")
    } - {"sp"}
    return sorted(
        {register for name in destinations for register in WORD_REGISTERS.get(name, (name,))}
    )


@pytest.fixture(scope="module")
def immediates(computer: Computer) -> Execution:
    """Run the immediate loads.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_immediates())


@pytest.fixture(scope="module")
def byte_moves(computer: Computer) -> Execution:
    """Run the byte moves.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_byte_moves())


@pytest.fixture(scope="module")
def word_moves(computer: Computer) -> Execution:
    """Run the word moves.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_word_moves())


@pytest.fixture(scope="module")
def address_walk(computer: Computer) -> Execution:
    """Run the copies over all address lines.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_address_walk())


@pytest.fixture(scope="module")
def memory_access(computer: Computer) -> Execution:
    """Run the loads and stores of every register.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_memory_access())


@pytest.fixture(scope="module")
def straddles(computer: Computer) -> dict[int, Execution]:
    """Run the instructions at page borders, keyed by the distance from opcode to border.

    Args:
        computer: Design under test.
    """
    return {distance: execute(computer, write_straddles(distance)) for distance in (1, 2, 3)}


@pytest.fixture(scope="module")
def preservation(computer: Computer) -> Execution:
    """Run the register dumps after each kind of data movement.

    Args:
        computer: Design under test.
    """
    return execute(computer, write_preservation())


@pytest.mark.parametrize("register", ARITHMETIC_REGISTERS)
def test_ldi_loads_every_bit_of_a_byte_register(immediates: Execution, register: str) -> None:
    """Load 0x00, 0xFF and a walking one.

    Args:
        immediates: Results of the immediate loads.
        register: Destination.
    """
    start = SLOTS + ARITHMETIC_REGISTERS.index(register) * 0x20
    observed = tuple(immediates.run.memory[start : start + len(BYTE_PATTERNS)])
    assert observed == BYTE_PATTERNS


@pytest.mark.parametrize("register", WORD_DESTINATIONS)
def test_ldi_loads_every_bit_of_a_word_register(immediates: Execution, register: str) -> None:
    """Load words whose high byte must reach the high half of the register.

    Args:
        immediates: Results of the immediate loads.
        register: Destination.
    """
    start = SLOTS + 0x100 + WORD_DESTINATIONS.index(register) * 0x20
    observed = read_words(immediates.run.memory, start, len(WORD_PATTERNS))
    assert observed == list(WORD_PATTERNS)


@pytest.mark.parametrize(("destination", "source"), BYTE_MOVES)
def test_mov_copies_a_byte_register(byte_moves: Execution, destination: str, source: str) -> None:
    """Copy two values, while all seven registers hold distinct values.

    Args:
        byte_moves: Results of all byte moves.
        destination: Register to write.
        source: Register to read.
    """
    index = SLOTS + BYTE_MOVES.index((destination, source))
    memory = byte_moves.run.memory
    assert (memory[index], memory[index + 0x80]) == (VALUES[source], COMPLEMENTS[source])


@pytest.mark.parametrize("destination", ARITHMETIC_REGISTERS)
def test_mov_changes_only_its_destination(byte_moves: Execution, destination: str) -> None:
    """Compare all registers after the six moves into one register.

    Args:
        byte_moves: Results of all byte moves.
        destination: Register that the moves write.
    """
    index = ARITHMETIC_REGISTERS.index(destination)
    last_source = [name for name in BYTE_REGISTERS if name != destination][-1]
    observed, _ = byte_moves.read_dump(SCRATCH + index * DUMP_SIZE)
    assert observed == VALUES | {destination: VALUES[last_source]}


def test_mov_between_sp_and_z_keeps_every_bit(word_moves: Execution) -> None:
    """Move words to SP and back, with Z complemented in between.

    Args:
        word_moves: Execution of the word moves.
    """
    observed = read_words(word_moves.run.memory, SLOTS, len(WORD_PATTERNS))
    assert observed == list(WORD_PATTERNS)


@pytest.mark.parametrize("address", PROGRAM_COUNTERS)
def test_mov_z_pc_reads_the_address_of_the_next_instruction(
    word_moves: Execution, address: int
) -> None:
    """Read PC directly before and at page borders.

    Args:
        word_moves: Results of the word moves.
        address: Address of the mov-z-pc instruction.
    """
    start = SLOTS + 0x40 + 2 * PROGRAM_COUNTERS.index(address)
    assert read_words(word_moves.run.memory, start, 1) == [address + 1]


def test_ld_reaches_every_address_line(address_walk: Execution) -> None:
    """Load a distinct byte through walking ones and walking zeros on the address bus.

    Args:
        address_walk: Observed address walk.
    """
    memory = write_address_walk().memory
    observed = [value for _, value in address_walk.run.writes]
    assert observed == [memory[address] for address in WALKING_ADDRESSES]


def test_st_reaches_every_address_line(address_walk: Execution) -> None:
    """Store through walking ones and walking zeros on the address bus.

    Args:
        address_walk: Observed address walk.
    """
    observed = [address for address, _ in address_walk.run.writes]
    assert observed == [SLOTS, *WALKING_ADDRESSES[:-1]]


@pytest.mark.parametrize("register", ARITHMETIC_REGISTERS)
def test_ld_and_st_transfer_every_register(memory_access: Execution, register: str) -> None:
    """Copy a byte and its complement with absolute addresses.

    Args:
        memory_access: Results of the memory accesses.
        register: Register that carries the bytes.
    """
    index = ARITHMETIC_REGISTERS.index(register)
    memory = memory_access.run.memory
    value = 0x31 + 7 * index
    assert (memory[SLOTS + index], memory[SLOTS + 10 + index]) == (value, value ^ 0xFF)


@pytest.mark.parametrize("register", POINTER_REGISTERS)
def test_ldx_and_stx_transfer_every_register(memory_access: Execution, register: str) -> None:
    """Copy a byte and its complement through the pointer in Z.

    Args:
        memory_access: Results of the memory accesses.
        register: Register that carries the bytes.
    """
    index = len(ARITHMETIC_REGISTERS) + POINTER_REGISTERS.index(register)
    memory = memory_access.run.memory
    value = 0x31 + 7 * index
    assert (memory[SLOTS + index], memory[SLOTS + 10 + index]) == (value, value ^ 0xFF)


def test_ldx_uses_every_bit_of_z(memory_access: Execution) -> None:
    """Load distinct bytes through pointers that walk a one over both halves of Z.

    Args:
        memory_access: Execution of the memory accesses.
    """
    start = SLOTS + 0x20
    observed = list(memory_access.run.memory[start : start + len(POINTERS)])
    assert observed == [0x91 + 6 * i for i in range(len(POINTERS))]


def test_stx_uses_every_bit_of_z(memory_access: Execution) -> None:
    """Store distinct bytes through pointers that walk a one over both halves of Z.

    Args:
        memory_access: Execution of the memory accesses.
    """
    observed = [memory_access.run.memory[address] for address in POINTERS]
    assert observed == [0x6E - 6 * i for i in range(len(POINTERS))]


@pytest.mark.parametrize("distance", (1, 2, 3))
def test_operands_load_across_page_borders(straddles: dict[int, Execution], distance: int) -> None:
    """Carry through all nibbles of PC and of the address register, including 0xFFFF to 0.

    Args:
        straddles: Results by distance.
        distance: Number of bytes from the opcode to the border.
    """
    execution = straddles[distance]
    observed = read_words(execution.run.memory, SLOTS, len(BORDERS))
    assert execution.run.is_halted
    assert observed == read_words(execution.reference.memory, SLOTS, len(BORDERS))


@pytest.mark.parametrize("border", BORDERS)
@pytest.mark.parametrize("distance", (1, 2, 3))
def test_instruction_bytes_are_read_in_order_across_a_border(
    straddles: dict[int, Execution], distance: int, border: int
) -> None:
    """Find the three instruction bytes and the next opcode in the bus traffic.

    Args:
        straddles: Results by distance.
        distance: Number of bytes from the opcode to the border.
        border: First address of the next page.
    """
    reads = straddles[distance].run.reads
    addresses = [(border - distance + i) & 0xFFFF for i in range(4)]
    assert addresses in [reads[i : i + 4] for i in range(len(reads) - 3)]


@pytest.mark.parametrize("group", GROUPS)
def test_data_movement_changes_only_its_destination(preservation: Execution, group: str) -> None:
    """Compare all registers and the flags after a group of instructions.

    Args:
        preservation: Results with one dump per group.
        group: Key of GROUPS.
    """
    observed, expected = preservation.read_dump(SLOTS + list(GROUPS).index(group) * DUMP_SIZE)
    untouched = set(BYTE_REGISTERS) - set(find_changed(GROUPS[group]))
    assert observed == expected
    assert {name: observed[name] for name in untouched} == {
        name: VALUES[name] for name in untouched
    }


@pytest.mark.parametrize("mnemonic", FLAG_LOADS)
@pytest.mark.parametrize(
    "value", [pytest.param(v, marks=mark_flag_load(v), id=f"{v:02X}") for v in (0x00, 0x80, 0x1F)]
)
def test_load_replaces_all_bits_of_the_flag_register(
    computer: Computer, mnemonic: str, value: int
) -> None:
    """Load FR from the bus and compare all registers.

    Args:
        computer: Design under test.
        mnemonic: Instruction that loads FR.
        value: Byte to load.
    """
    observed, expected = execute(computer, write_flag_load(mnemonic, value)).read_dump(SLOTS)
    assert observed["fr"] == value
    assert observed == expected


@pytest.mark.parametrize(
    "value", [pytest.param(v, marks=mark_flag_load(v), id=f"{v:02X}") for v in BYTE_PATTERNS]
)
def test_every_bit_of_the_flag_register_can_be_read(computer: Computer, value: int) -> None:
    """Copy FR with all moves, st and stx after ldi loaded it.

    Args:
        computer: Design under test.
        value: Byte in FR.
    """
    run = execute(computer, write_flag_reads(value)).run
    assert run.writes == [(SLOTS + i, value) for i in range(8)]
    assert run.is_halted


@pytest.mark.parametrize("fixture", FIXTURES)
def test_program_makes_only_the_expected_writes(
    request: pytest.FixtureRequest, fixture: str
) -> None:
    """Compare the complete write traffic and check that no node has two drivers.

    Args:
        request: Pytest request.
        fixture: Name of the fixture with the execution.
    """
    execution = request.getfixturevalue(fixture)
    run = execution.run
    assert run.is_halted
    assert run.writes == [(address, value) for address, value, _ in execution.reference.writes]
    assert not run.contentions
