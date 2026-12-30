from dataclasses import dataclass

import pytest

from verification.computer import Computer, Run
from verification.harness import DUMP_SIZE, STACK, Execution, dump_registers, execute
from verification.instructions.test_data_movement import (
    FLAG_ADDITIONS,
    VALUES,
    load_state,
    set_flags,
)
from verification.isa import CONDITIONS, Program

MAIN = 0x6000
SUBROUTINES = (0x9180, 0x0A40, 0xC7F0)
DUMPS = 0xE000
FLAGS = tuple(range(0x00, 0x100, 0x20))
GROUPS = {
    "jump": [f"j{condition}-[word]" for condition in CONDITIONS] + ["jmp-[word]"],
    "jumpx": [f"j{condition}x" for condition in CONDITIONS] + ["jmpx"],
    "call": [f"c{condition}-[word]" for condition in CONDITIONS] + ["call-[word]"],
    "return": [f"r{condition}" for condition in CONDITIONS] + ["ret"],
}
TRANSFERS = [mnemonic for group in GROUPS.values() for mnemonic in group]
SKIPPED = {
    f"{prefix}{condition}-[word]": flags
    for prefix in "jc"
    for flags, conditions in ((0x00, ("z", "nc", "m")), (0xC0, ("nz", "c")), (0x60, ("p",)))
    for condition in conditions
}
HARMFUL_MNEMONICS = ("push-ac", "inc-ac", "ldi-ac-[byte]", "st-[word]-ac", "jmp-[word]", "hlt")
CARRY_SITES = (0x10FD, 0x20FE, 0x30FF, 0x7FFE, 0xFFFD)


@dataclass
class Survey:
    """Every control transfer executed once with the same flags.

    Attributes:
        run: Observed bus traffic.
        targets: Target address of each instruction.
        sites: Address of each instruction.
        next_site: Address after the last instruction.
    """

    run: Run
    targets: dict[str, int]
    sites: dict[str, int]
    next_site: int


def is_taken(mnemonic: str, flags: int) -> bool:
    """Evaluate the condition in the name of a control transfer.

    Args:
        mnemonic: Member of TRANSFERS.
        flags: Flag register.

    Returns:
        True when the transfer must happen.
    """
    condition = mnemonic.removesuffix("-[word]").removesuffix("x")[1:]
    return condition not in CONDITIONS or CONDITIONS[condition](flags)


def load_flags(program: Program, flags: int, target: str) -> None:
    """Set the flags in the way that works on the design under test.

    The boards compute a wrong zero flag (BUG-001) and Logisim cannot load set flags from the
    bus. Only the bus can set zero and sign together.

    Args:
        program: Program to extend.
        flags: Flag register with 0 in the unused bits.
        target: Design under test.
    """
    if target == "logisim" and flags in FLAG_ADDITIONS:
        set_flags(program, flags)
    else:
        program.emit("ldi-fr-[byte]", flags)


def start_program(target: str, flags: int) -> Program:
    """Begin a program in the middle of memory with a stack and known flags.

    Args:
        target: Design under test.
        flags: Flag register.

    Returns:
        Program positioned after the setup.
    """
    program = Program()
    program.emit("jmp-[word]", MAIN)
    program.address = MAIN
    load_flags(program, flags, target)
    program.emit("ldi-sp-[word]", STACK)
    return program


def run_survey(computer: Computer, target: str, flags: int) -> Survey:
    """Execute all control transfers and return to the next one after each taken transfer.

    Taken returns find their targets on a stack without gaps, so an untaken return that moves SP
    diverts all later ones. Half of the targets lie before the program, and the half changes
    with the flags.

    Args:
        computer: Design under test.
        target: Name of the design under test.
        flags: Flag register during all transfers.

    Returns:
        The run with the addresses of the instructions and targets.
    """
    program = start_program(target, flags)
    targets, sites, returns = {}, {}, []
    for i, mnemonic in enumerate(TRANSFERS):
        is_backward = (i + flags.bit_count()) % 2 == 0
        targets[mnemonic] = (0x0155 if is_backward else 0x8155) + 0x0293 * i
        if mnemonic == GROUPS["return"][0]:
            program.emit("ldi-sp-[word]", STACK + 0x40)
        if mnemonic in GROUPS["jumpx"]:
            program.emit("ldi-z-[word]", targets[mnemonic])
        if mnemonic in GROUPS["return"] and is_taken(mnemonic, flags):
            returns.append(targets[mnemonic])
        sites[mnemonic] = program.emit(mnemonic, targets[mnemonic] if "[word]" in mnemonic else 0)
        program.place(
            targets[mnemonic], bytes([program.opcodes["jmp-[word]"]]) + program.address.to_bytes(2)
        )
    program.place(STACK + 0x41, b"".join(address.to_bytes(2) for address in returns))
    next_site = program.address
    program.emit("push-fr")
    program.emit("hlt")
    return Survey(computer.run(bytes(program.memory), 1000), targets, sites, next_site)


@pytest.fixture(
    scope="module",
    params=[
        pytest.param(flags, marks=pytest.mark.bug("BUG-018"))
        if flags not in FLAG_ADDITIONS
        else flags
        for flags in FLAGS
    ],
    ids=lambda flags: f"fr={flags:02X}",
)
def flags(request: pytest.FixtureRequest) -> int:
    """Select one of the eight flag combinations.

    Args:
        request: Pytest request.

    Returns:
        Flag register.
    """
    return request.param


@pytest.fixture(scope="module")
def survey(computer: Computer, target: str, flags: int) -> Survey:
    """Run all control transfers with one flag combination.

    Args:
        computer: Design under test.
        target: Design under test.
        flags: Flag register value.
    """
    return run_survey(computer, target, flags)


@pytest.mark.parametrize("group", GROUPS)
def test_transfer_follows_its_condition(survey: Survey, flags: int, group: str) -> None:
    """Find the targets among the fetched addresses.

    Args:
        survey: Results of all transfers.
        flags: Flag register during the transfers.
        group: Kind of transfer.
    """
    observed = {name: survey.targets[name] in survey.run.reads for name in GROUPS[group]}
    assert observed == {name: is_taken(name, flags) for name in GROUPS[group]}


def test_calls_push_the_return_address(survey: Survey, flags: int) -> None:
    """Compare all writes, which only taken calls and the last push perform.

    Args:
        survey: Results of all transfers.
        flags: Flag register during the transfers.
    """
    returns = [survey.sites[name] + 3 for name in GROUPS["call"] if is_taken(name, flags)]
    pushed = [byte for address in returns for byte in reversed(address.to_bytes(2))]
    expected = [(STACK - i, byte) for i, byte in enumerate(pushed)]
    pop_count = 2 * sum(is_taken(name, flags) for name in GROUPS["return"])
    assert survey.run.writes == [*expected, (STACK + 0x40 + pop_count, flags)]


def test_transfers_reach_the_end_without_contention(survey: Survey) -> None:
    """Reach the instruction after the last transfer and halt there.

    Args:
        survey: Observed results of the survey.
    """
    assert survey.next_site in survey.run.reads
    assert survey.run.is_halted
    assert not survey.run.contentions


@pytest.mark.parametrize("mnemonic", SKIPPED)
def test_untaken_transfer_skips_its_operand(computer: Computer, target: str, mnemonic: str) -> None:
    """Skip operands that would change AC, write memory, jump or halt when executed.

    This is the regression test of BUG-009.

    Args:
        computer: Design under test.
        target: Name of the design under test.
        mnemonic: Conditional jump or call.
    """
    program = start_program(target, SKIPPED[mnemonic])
    program.emit("ldi-ac-[byte]", 0x5A)
    for harmful in HARMFUL_MNEMONICS:
        program.emit(mnemonic, program.opcodes[harmful] * 0x0101)
    program.emit("push-ac")
    last = program.emit("hlt")
    run = computer.run(bytes(program.memory), 200)
    assert run.writes == [(STACK, 0x5A)]
    assert run.is_halted
    assert run.reads[-1] == last


@pytest.fixture(scope="module")
def nested_calls(computer: Computer) -> Execution:
    """Run three nested subroutines twice, each with a word of its own on the stack.

    Args:
        computer: Design under test.
    """
    program = Program()
    program.emit("jmp-[word]", MAIN)
    program.address = MAIN
    load_state(program, VALUES)
    program.emit("ldi-sp-[word]", STACK)
    for _ in range(2):
        program.emit("call-[word]", SUBROUTINES[0])
    dump_registers(program, DUMPS)
    program.emit("hlt")
    for i, address in enumerate(SUBROUTINES):
        program.address = address
        program.emit("push-pc")
        if i + 1 < len(SUBROUTINES):
            program.emit("call-[word]", SUBROUTINES[i + 1])
        program.emit("pop-x")
        program.emit("ret")
    return execute(computer, program)


def test_nested_calls_return_in_reverse_order(nested_calls: Execution) -> None:
    """Compare every pushed address with the model and the depth with two bytes per word.

    Args:
        nested_calls: Execution of the nested calls.
    """
    writes = nested_calls.run.writes[:-DUMP_SIZE]
    assert (
        writes
        == [(address, value) for address, value, _ in nested_calls.reference.writes][:-DUMP_SIZE]
    )
    assert [address for address, _ in writes] == [STACK - i for i in range(12)] * 2


def test_nested_calls_keep_the_registers(nested_calls: Execution) -> None:
    """Change only X, which the subroutines load.

    Args:
        nested_calls: Execution of the nested calls.
    """
    observed, _ = nested_calls.read_dump(DUMPS)
    high, low = (SUBROUTINES[0] + 1).to_bytes(2)
    assert observed == VALUES | {"xh": high, "ac": low}
    assert nested_calls.run.is_halted


@pytest.mark.parametrize("mnemonic", ("call-[word]", "jz-[word]"), ids=("taken", "untaken"))
def test_transfer_across_a_carry_of_the_program_counter(
    computer: Computer, target: str, mnemonic: str
) -> None:
    """Continue after instructions whose bytes lie on both sides of a page border.

    The last instruction ends at 0xFFFF, so the program counter wraps to 0, where the program
    has stored hlt.

    Args:
        computer: Design under test.
        target: Name of the design under test.
        mnemonic: Instruction at the border.
    """
    program = start_program(target, 0x00)
    halt = program.opcodes["hlt"]
    program.emit("ldi-ac-[byte]", halt)
    program.emit("st-[word]-ac", 0x0000)
    program.emit("jmp-[word]", CARRY_SITES[0])
    subroutine = program.emit("ret")
    for i, site in enumerate(CARRY_SITES):
        program.address = site
        program.emit(mnemonic, subroutine)
        if i + 1 < len(CARRY_SITES):
            program.emit("jmp-[word]", CARRY_SITES[i + 1])
    run = computer.run(bytes(program.memory), 300)
    returns = [(site + 3) & 0xFFFF for site in CARRY_SITES if mnemonic == "call-[word]"]
    pushes = [
        push for address in returns for push in ((STACK, address & 0xFF), (STACK - 1, address >> 8))
    ]
    assert run.writes == [(0x0000, halt), *pushes]
    assert run.is_halted
    assert run.reads[-1] == 0x0000
