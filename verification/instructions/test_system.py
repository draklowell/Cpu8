from dataclasses import dataclass

import pytest

from verification.computer import Bus, Computer, Run, Signals
from verification.harness import STACK
from verification.isa import Program

MAIN = 0x0200
SUBROUTINE = 0xA5C3
CALL_CLOCKS = 13
OUTPUTS = 0x4000
HANDLER_MARK = 0x5000
VALUES = (0x3C, 0x81, 0x5E, 0xE7)
VECTORS = 0x1C00
SYMMETRIC_HANDLER = 0x2323
HANDLER = 0x2345
SCENARIOS = {
    "enabled": (("nop", "inte"), 24),
    "after reset": (("nop", "nop"), 24),
    "pending": (("intd", "inte"), 17),
}
SCENARIO_BUGS = {
    "enabled": ("BUG-013", "BUG-014"),
    "after reset": ("BUG-013", "BUG-014"),
    "pending": ("BUG-014",),
}


@dataclass
class Interruption:
    """Program that a device interrupts once.

    Attributes:
        run: Observed bus traffic and memory.
        sites: Addresses of the instructions of the interrupted program.
        acknowledge: Clock of the acknowledge, or None when the request was not accepted.
    """

    run: Run
    sites: list[int]
    acknowledge: int | None


def reset(computer: Computer, is_clock_high: bool = False) -> None:
    """Pulse the reset input and release it while the clock is low.

    Args:
        computer: Design under test, with the clock low.
        is_clock_high: Whether to raise the clock before the reset.
    """
    if is_clock_high:
        computer.apply(True, Signals())
    computer.apply(is_clock_high, Signals(is_reset=True))
    computer.apply(False, Signals(is_reset=True))
    computer.apply(False, Signals())


def advance(computer: Computer, memory: bytearray, signals: Signals) -> Bus:
    """Execute one clock and store the byte that the CPU writes.

    Args:
        computer: Design under test.
        memory: Memory connected to the CPU, changed in place.
        signals: External inputs during the clock.

    Returns:
        The bus in the second half of the clock.
    """
    computer.apply(True, signals)
    bus = computer.apply(False, signals)
    if bus.is_writing and bus.address is not None and bus.data is not None:
        memory[bus.address] = bus.data
    return bus


def write_call_program() -> tuple[Program, int]:
    """Assemble a program with a call, which is the longest instruction, and a halt.

    Returns:
        The program and the address of the call.
    """
    program = Program()
    program.emit("ldi-ac-[byte]", 0x96)
    program.emit("ldi-sp-[word]", STACK)
    call = program.emit("call-[word]", SUBROUTINE)
    program.address = SUBROUTINE
    program.emit("push-ac")
    program.emit("hlt")
    return program, call


def find_read(buses: list[Bus], address: int) -> int:
    """Find the first clock that reads an address.

    Args:
        buses: Bus of every clock.
        address: Address to find.

    Returns:
        Index of the clock.
    """
    return next(i for i, bus in enumerate(buses) if bus.is_reading and bus.address == address)


def interrupt(
    computer: Computer,
    scenario: str,
    request_clock: int | None,
    code: int = 0x10,
    handler: int = SYMMETRIC_HANDLER,
) -> Interruption:
    """Run a program while a device requests service until the CPU acknowledges it.

    Args:
        computer: Design under test.
        scenario: Key of SCENARIOS, or "disabled".
        request_clock: First clock of the request, or None for no request.
        code: Byte that the device drives during the acknowledge.
        handler: Address of the interrupt handler.

    Returns:
        The observed run.
    """
    program = Program()
    prologue = ("nop", "intd") if scenario == "disabled" else SCENARIOS[scenario][0]
    sites = [
        program.emit("ldi-sp-[word]", STACK),
        program.emit("ldi-xh-[byte]", 0xA9),
        *(program.emit(mnemonic) for mnemonic in prologue),
    ]
    for i, value in enumerate(VALUES):
        sites += [
            program.emit("ldi-ac-[byte]", value),
            program.emit("st-[word]-ac", OUTPUTS + i),
        ]
    sites.append(program.emit("hlt"))
    program.place(VECTORS + code, handler.to_bytes(2))
    program.address = handler
    program.emit("st-[word]-xh", HANDLER_MARK)
    program.emit("ret")

    run = Run(program.memory)
    computer.restart(run.memory, code)
    reset(computer)
    acknowledge = None
    for clock in range(160):
        is_requested = request_clock is not None and clock >= request_clock and acknowledge is None
        bus = advance(computer, run.memory, Signals(is_interrupting=is_requested))
        run.buses.append(bus)
        if bus.is_reading:
            run.reads.append(bus.address)
        if bus.is_writing:
            run.writes.append((bus.address, bus.data))
        if bus.is_acknowledging:
            acknowledge = clock
        if bus.is_halted:
            run.is_halted = True
            break
    return Interruption(run, sites, acknowledge)


@pytest.fixture(
    scope="module",
    params=[
        pytest.param(name, marks=pytest.mark.bug(*bugs)) for name, bugs in SCENARIO_BUGS.items()
    ],
)
def interruption(computer: Computer, request: pytest.FixtureRequest) -> Interruption:
    """Run one scenario in which interrupts are enabled.

    Args:
        computer: Design under test.
        request: Pytest request with the parameter.
    """
    return interrupt(computer, request.param, SCENARIOS[request.param][1])


@pytest.mark.parametrize("is_clock_high", (False, True), ids=("clock low", "clock high"))
def test_reset_during_every_step_restarts_the_program(
    computer: Computer, is_clock_high: bool
) -> None:
    """Interrupt a call in each of its steps and compare the restarted program each time.

    Args:
        computer: Design under test.
        is_clock_high: Clock level at the beginning of the reset.
    """
    program, call = write_call_program()
    expected = computer.run(bytes(program.memory), 80).buses
    first, last = find_read(expected, call), find_read(expected, SUBROUTINE)
    assert last - first == CALL_CLOCKS
    computer.restart(program.memory, 0)
    reset(computer)
    for stop in (*range(first, last + 1), len(expected) - 1):
        observed = [advance(computer, program.memory, Signals()) for _ in range(stop + 1)]
        assert observed == expected[: stop + 1]
        reset(computer, is_clock_high)


def test_reset_leaves_the_halt_state(computer: Computer) -> None:
    """Read the opcode at address 0 first after a halt and a reset.

    Args:
        computer: Design under test.
    """
    program, _ = write_call_program()
    run = computer.run(bytes(program.memory), 80)
    assert run.is_halted
    reset(computer)
    buses = [advance(computer, run.memory, Signals()) for _ in range(6)]
    assert not any(bus.is_halted for bus in buses)
    assert next(bus.address for bus in buses if bus.is_reading) == 0x0000


@pytest.mark.parametrize("is_interrupting", (False, True), ids=("idle", "interrupt request"))
def test_halt_is_permanent(computer: Computer, is_interrupting: bool) -> None:
    """Keep the halt signal and stay off the bus, even with a pending interrupt.

    Args:
        computer: Design under test.
        is_interrupting: Whether an interrupt is requested during the halt.
    """
    program, _ = write_call_program()
    run = computer.run(bytes(program.memory), 80)
    assert run.is_halted
    signals = Signals(is_interrupting=is_interrupting)
    for _ in range(20):
        bus = advance(computer, run.memory, signals)
        assert bus.is_halted
        assert not (bus.is_reading or bus.is_writing or bus.is_acknowledging)
        assert bus.address == run.buses[-1].address


def test_disabled_interrupt_is_ignored(computer: Computer) -> None:
    """Compare every clock with a run without a request.

    Args:
        computer: Design under test.
    """
    observed = interrupt(computer, "disabled", 24)
    expected = interrupt(computer, "disabled", None)
    assert observed.run.buses == expected.run.buses
    assert observed.run.is_halted
    assert observed.run.memory[OUTPUTS : OUTPUTS + len(VALUES)] == bytes(VALUES)


def test_interrupt_pushes_the_next_instruction(interruption: Interruption) -> None:
    """Push the address after the last executed instruction in big-endian order.

    Args:
        interruption: Program that was interrupted once.
    """
    assert interruption.acknowledge is not None
    before = interruption.run.buses[: interruption.acknowledge]
    reads = {bus.address for bus in before if bus.is_reading}
    following = next(site for site in interruption.sites if site not in reads)
    pushes = [(bus.address, bus.data) for bus in before if bus.is_writing][-2:]
    assert pushes == [(STACK, following & 0xFF), (STACK - 1, following >> 8)]


def test_interrupt_reads_the_vector_table(interruption: Interruption) -> None:
    """Acknowledge once and then read the entry that the interrupt code selects.

    Args:
        interruption: Program that was interrupted once.
    """
    assert interruption.acknowledge is not None
    after = interruption.run.buses[interruption.acknowledge + 1 :]
    assert not any(bus.is_acknowledging for bus in after)
    assert next(bus.address for bus in after if bus.is_reading) == VECTORS + 0x10


def test_interrupted_program_continues(interruption: Interruption) -> None:
    """Execute the handler once and complete the interrupted program afterwards.

    Args:
        interruption: Program that was interrupted once.
    """
    run = interruption.run
    assert run.is_halted
    assert run.writes.count((HANDLER_MARK, 0xA9)) == 1
    assert run.memory[OUTPUTS : OUTPUTS + len(VALUES)] == bytes(VALUES)


@pytest.mark.bug("BUG-012", "BUG-014")
def test_interrupt_vector_is_a_big_endian_word(computer: Computer) -> None:
    """Start a handler whose address has two different bytes.

    Args:
        computer: Design under test.
    """
    run = interrupt(computer, "pending", SCENARIOS["pending"][1], 0x3E, HANDLER).run
    assert VECTORS + 0x3E in run.reads
    assert VECTORS + 0x3F in run.reads
    assert HANDLER in run.reads
    assert run.is_halted


@pytest.mark.bug("BUG-013", "BUG-014")
def test_request_in_any_step_waits_for_the_next_instruction(computer: Computer) -> None:
    """Raise requests in ten consecutive clocks and expect the same program result.

    Args:
        computer: Design under test.
    """
    for clock in range(24, 34):
        code = 0x11 * (clock - 24)
        interruption = interrupt(computer, "enabled", clock, code)
        run = interruption.run
        assert interruption.acknowledge is not None, clock
        assert VECTORS + code in run.reads, clock
        returned = run.memory[STACK - 1] << 8 | run.memory[STACK]
        assert returned in interruption.sites, clock
        assert run.reads.count(returned) == 1, clock
        assert run.writes.count((HANDLER_MARK, 0xA9)) == 1, clock
        assert run.memory[OUTPUTS : OUTPUTS + len(VALUES)] == bytes(VALUES), clock
        assert run.is_halted, clock


def test_wait_repeats_a_write_without_side_effects(computer: Computer) -> None:
    """Hold the wait input during a write and expect the same bus traffic, only stretched.

    The write step of st changes neither PC nor SP, so its repetition is harmless.

    Args:
        computer: Design under test.
    """
    program = Program()
    program.emit("ldi-ac-[byte]", 0x96)
    program.emit("st-[word]-ac", OUTPUTS)
    program.emit("st-[word]-ac", OUTPUTS + 1)
    program.emit("hlt")
    expected = computer.run(bytes(program.memory), 80).buses
    write = next(clock for clock, bus in enumerate(expected) if bus.is_writing)
    memory = program.memory
    computer.restart(memory, 0)
    reset(computer)
    observed = [advance(computer, memory, Signals()) for _ in range(write + 1)]
    computer.apply(False, Signals(is_waiting=True))
    observed += [advance(computer, memory, Signals(is_waiting=True)) for _ in range(5)]
    computer.apply(False, Signals())
    observed += [advance(computer, memory, Signals()) for _ in expected[write + 1 :]]
    assert observed == [*expected[:write], *[expected[write]] * 6, *expected[write + 1 :]]
    assert observed[-1].is_halted
