import importlib
import random
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import groupby
from types import ModuleType

import pytest
from simulator.engine.cadstar import RawNetlist

from verification.circuit import Circuit
from verification.computer import MICROCODE
from verification.netlists import ROOT
from verification.repairs import REPAIRS, apply_repairs, find_net

type Levels = dict[str, bool | None]

NOT_CLOCK = "BP.B73"
PULSE = "BP.B74"
RESET = "BP.A69"
NOT_WAIT = "BP.A68"
NOT_HALT = "BP.B46"
NOT_STEP_CLEAR = "BP.B45"
INTERRUPT_REQUEST = "BP.A67"
NOT_INTERRUPT = "BP.A49"
INTERRUPT = "BP.A79"
NOT_INTERRUPT_ENABLE = "BP.B57"
NOT_INTERRUPT_DISABLE = "BP.B58"
LOAD_INSTRUCTION = "BP.A29"
NOT_LOAD_FLAGS = "BP.A28"
NOT_UPDATE_FLAGS = "BP.B39"
NOT_READ_FLAGS = "BP.B28"
BUS = tuple(f"BP.A{pin}" for pin in range(51, 59))
OPCODE = tuple(f"BP.A{pin}" for pin in range(33, 41))
FLAGS = tuple(f"BP.A{pin}" for pin in range(42, 45))
STEP = tuple(f"BP.A{pin}" for pin in range(45, 49))
ALU_FLAGS = ("BP.A62", "BP.A61", "BP.A60")
LOAD_CODE = ("BP.B33", "BP.B34", "BP.B35", "BP.B36")
NOT_LOAD_CODE_4 = "BP.B79"
DRIVE_CODE = ("BP.B40", "BP.B42", "BP.B43", "BP.B44")
NOT_DRIVE_CODE_4 = "BP.B80"

LOAD_LINES = {
    0x01: ("BP.A14", False),
    0x02: ("BP.A15", True),
    0x03: ("BP.A16", True),
    0x04: ("BP.A17", True),
    0x05: ("BP.A18", True),
    0x06: ("BP.A19", False),
    0x07: ("BP.A20", False),
    0x08: ("BP.A21", False),
    0x09: ("BP.A22", False),
    0x0A: ("BP.A24", False),
    0x0B: ("BP.A25", False),
    0x0C: ("BP.A26", False),
    0x0D: ("BP.A27", False),
    0x0E: (NOT_LOAD_FLAGS, False),
    0x10: ("BP.A30", True),
    0x11: ("BP.A31", True),
}
DRIVE_LINES = {
    0x01: ("BP.B14", False),
    0x02: ("BP.B15", False),
    0x03: ("BP.B16", False),
    0x04: ("BP.B17", False),
    0x05: ("BP.B18", False),
    0x06: ("BP.B19", False),
    0x07: ("BP.B20", False),
    0x08: ("BP.B21", False),
    0x09: ("BP.B22", False),
    0x0A: ("BP.B24", False),
    0x0B: ("BP.B25", False),
    0x0C: ("BP.B26", False),
    0x0D: ("BP.B27", False),
    0x0E: (NOT_READ_FLAGS, False),
    0x0F: ("BP.B29", False),
    0x10: ("BP.B30", False),
    0x11: ("BP.B31", False),
}
IMAGE_PINS = (
    ("BP.B35", "BP.B34", "BP.B33", "BP.B40", "BP.B39", "BP.B38", "BP.B37", "BP.B36"),
    ("BP.B44", "BP.B43", "BP.B42", "BP.B49", "BP.B48", "BP.B47", "BP.B46", "BP.B45"),
    ("BP.B53", "BP.B52", "BP.B51", "BP.B80", "BP.B79", "BP.B56", "BP.B55", "BP.B54"),
    ("BP.B57", "BP.B58", "BP.B60", "BP.B61"),
)
CONTROL_LINES = {
    ("bus_reader", 0x01): ("BP.B33", True),
    ("bus_reader", 0x02): ("BP.B34", True),
    ("bus_reader", 0x04): ("BP.B35", True),
    ("bus_reader", 0x08): ("BP.B36", True),
    ("bus_reader", 0x10): (NOT_LOAD_CODE_4, False),
    ("bus_writer", 0x01): ("BP.B40", True),
    ("bus_writer", 0x02): ("BP.B42", True),
    ("bus_writer", 0x04): ("BP.B43", True),
    ("bus_writer", 0x08): ("BP.B44", True),
    ("bus_writer", 0x10): (NOT_DRIVE_CODE_4, False),
    ("alu_mode", 1): ("BP.B37", True),
    ("alu_carry", 1): ("BP.B38", False),
    ("alu_selection", 1): ("BP.B48", True),
    ("alu_selection", 2): ("BP.B49", True),
    ("alu_selection", 4): ("BP.B51", True),
    ("alu_selection", 8): ("BP.B52", True),
    ("flags_from_alu", 1): (NOT_UPDATE_FLAGS, False),
    ("step_counter_clear", 1): (NOT_STEP_CLEAR, False),
    ("halt", 1): (NOT_HALT, False),
    ("program_counter_increment", 1): ("BP.B47", True),
    ("stack_pointer_decrement", 1): ("BP.B53", True),
    ("stack_pointer_increment", 1): ("BP.B54", True),
    ("accumulator_shift_left", 1): ("BP.B55", True),
    ("accumulator_shift_right", 1): ("BP.B56", True),
    ("interrupt_enable", 1): (NOT_INTERRUPT_ENABLE, False),
    ("interrupt_disable", 1): (NOT_INTERRUPT_DISABLE, False),
    ("address_decrement", 1): ("BP.B60", True),
    ("address_increment", 1): ("BP.B61", True),
}
INTERRUPT_CONSTANT = 0x1C
INTERRUPT_CONSTANT_CODE = 0x0F
LOAD_INSTRUCTION_CODE = 0x0F
BANK_SIZE = 0x8000


def apply_levels(circuit: Circuit, levels: Levels) -> None:
    """Drive connector pins together and wait until the boards settle.

    Args:
        circuit: Boards under test.
        levels: Levels by connector pin, where None releases a pin.
    """
    for pad, level in levels.items():
        circuit.drive(pad, level)
    circuit.settle()


def split_bits(pads: tuple[str, ...], value: int) -> Levels:
    """Spread a number over connector pins.

    Args:
        pads: Pins from the least significant bit.
        value: Number to spread.

    Returns:
        Levels by connector pin.
    """
    return {pad: bool(value >> i & 1) for i, pad in enumerate(pads)}


def read_number(circuit: Circuit, pads: tuple[str, ...]) -> int | None:
    """Combine connector pins into a number.

    Args:
        circuit: Boards under test.
        pads: Pins from the least significant bit.

    Returns:
        The number, or None when a pin is undriven.
    """
    levels = [circuit.read(pad) for pad in pads]
    if None in levels:
        return None
    return sum(bool(level) << i for i, level in enumerate(levels))


def encode_load(code: int) -> Levels:
    """Encode the bus code that selects the loading component.

    Args:
        code: Five-bit code.

    Returns:
        Levels of the code lines, where bit 4 is inverted.
    """
    return split_bits(LOAD_CODE, code) | {NOT_LOAD_CODE_4: not code & 0x10}


def encode_drive(code: int) -> Levels:
    """Encode the bus code that selects the driving component.

    Args:
        code: Five-bit code.

    Returns:
        Levels of the code lines, where bit 4 is inverted.
    """
    return split_bits(DRIVE_CODE, code) | {NOT_DRIVE_CODE_4: not code & 0x10}


def run_clock(circuit: Circuit) -> None:
    """Apply one rising and one falling clock edge.

    Args:
        circuit: Boards under test with a low clock.
    """
    apply_levels(circuit, {NOT_CLOCK: False})
    apply_levels(circuit, {NOT_CLOCK: True})


def load_flags(circuit: Circuit, value: int) -> None:
    """Load the flag register from the bus in one clock.

    Args:
        circuit: Boards under test with a low clock.
        value: Byte to load.
    """
    apply_levels(circuit, split_bits(BUS, value) | {NOT_LOAD_FLAGS: False})
    apply_levels(circuit, {NOT_CLOCK: False})
    apply_levels(circuit, {NOT_LOAD_FLAGS: True})
    apply_levels(circuit, dict.fromkeys(BUS) | {NOT_CLOCK: True})


def read_flags(circuit: Circuit) -> int | None:
    """Read the flag register over the bus.

    Args:
        circuit: Boards under test with a released bus.

    Returns:
        The byte on the bus, or None when the register does not drive it.
    """
    apply_levels(circuit, {NOT_READ_FLAGS: False})
    value = read_number(circuit, BUS)
    apply_levels(circuit, {NOT_READ_FLAGS: True})
    return value


def trace_pulse(circuit: Circuit, is_clock_high: bool) -> list[bool | None]:
    """Record the load pulse after a clock edge.

    Args:
        circuit: Settled core_2 board.
        is_clock_high: Clock level after the edge.

    Returns:
        Successive different levels, which start with the level before the edge.
    """
    levels = [circuit.read(PULSE)]
    circuit.drive(NOT_CLOCK, not is_clock_high)
    while circuit.awake:
        circuit.tick()
        levels.append(circuit.read(PULSE))
    return [level for level, _ in groupby(levels)]


@pytest.fixture
def core_1(boards: dict[str, RawNetlist]) -> Circuit:
    """Power core_1 alone with idle inputs after a reset.

    Args:
        boards: Unmodified boards.

    Returns:
        The settled board with a low clock.
    """
    circuit = Circuit({"C1": boards["C1"]})
    idle = {NOT_CLOCK: True, NOT_INTERRUPT_ENABLE: True, NOT_INTERRUPT_DISABLE: True}
    idle |= {INTERRUPT_REQUEST: False, RESET: True}
    apply_levels(circuit, encode_load(0) | encode_drive(0) | split_bits(BUS, 0) | idle)
    apply_levels(circuit, {RESET: False})
    return circuit


def start_core_2(board: RawNetlist, roms: dict[str, bytes]) -> Circuit:
    """Power core_2 alone with idle inputs after a reset.

    Args:
        board: Netlist of core_2.
        roms: Microcode images keyed by the ROM reference.

    Returns:
        The settled board with a low clock.
    """
    circuit = Circuit({"C2": board}, roms)
    inactive = (NOT_CLOCK, NOT_WAIT, NOT_HALT, NOT_STEP_CLEAR)
    inactive += (NOT_LOAD_FLAGS, NOT_UPDATE_FLAGS, NOT_READ_FLAGS, NOT_INTERRUPT)
    idle = dict.fromkeys(inactive, True) | dict.fromkeys(ALU_FLAGS + OPCODE, False)
    apply_levels(circuit, idle | {RESET: True})
    apply_levels(circuit, {RESET: False})
    return circuit


@pytest.fixture
def core_2(boards: dict[str, RawNetlist]) -> Circuit:
    """Power core_2 alone with empty ROMs.

    Args:
        boards: Unmodified boards.

    Returns:
        The settled board with a low clock.
    """
    return start_core_2(boards["C2"], {})


@pytest.fixture(scope="module")
def readable_boards(boards: dict[str, RawNetlist], target: str) -> dict[str, RawNetlist]:
    """Correct only the ROM write enable, because a ROM in write mode returns no data.

    The write enable of the unmodified boards has its own test.

    Args:
        boards: Unmodified boards.
        target: Design under test.

    Returns:
        Boards on which the ROMs can be read.
    """
    return apply_repairs(boards, [repair for repair in REPAIRS[target] if repair.bug == "BUG-002"])


@pytest.fixture(scope="module")
def compiler() -> Iterator[ModuleType]:
    """Import the microcode compiler, which defines the control word.

    Yields:
        The compiler module.
    """
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(ROOT / "microcode")
        yield importlib.import_module("compiler")


@dataclass
class RomReadout:
    """Control lines observed while the ROMs were addressed over the backplane.

    Attributes:
        roms: Programmed images keyed by the ROM reference.
        words: Levels of all control lines by intended address.
        conflicts: Nets with several drivers by intended address.
    """

    roms: dict[str, bytes]
    words: dict[int, Levels]
    conflicts: dict[int, dict[str, list[str]]]


@pytest.fixture(scope="module", params=["microcode", "random"])
def readout(request: pytest.FixtureRequest, readable_boards: dict[str, RawNetlist]) -> RomReadout:
    """Read ROM images through the real flag register and step counter.

    core_3 receives the address that core_2 puts on the backplane. The microcode has equal
    words at many addresses, which can hide exchanged address lines. Random images do not.

    Args:
        request: Kind of images to program.
        readable_boards: Boards on which the ROMs can be read.

    Returns:
        Observed control lines for all steps, all flags and random opcodes.
    """
    generator = random.Random(8)
    roms = {
        f"TABLE{i + 1}": (MICROCODE / f"table{i}.bin").read_bytes()
        if request.param == "microcode"
        else generator.randbytes(BANK_SIZE)
        for i in range(8)
    }
    core_2 = start_core_2(readable_boards["C2"], roms)
    core_3 = Circuit({"C3": readable_boards["C3"]}, roms)
    words = {}
    conflicts = {}
    for flags in range(8):
        load_flags(core_2, flags << 5)
        apply_levels(core_2, {RESET: True})
        apply_levels(core_2, {RESET: False})
        for step in range(16):
            for bank in (0, 1):
                opcode = generator.randrange(256)
                address = opcode | flags << 8 | step << 11 | bank << 15
                apply_levels(core_2, split_bits(OPCODE, opcode) | {NOT_INTERRUPT: bool(bank)})
                lines = (*OPCODE, *FLAGS, *STEP, NOT_INTERRUPT, INTERRUPT)
                apply_levels(core_3, {pad: core_2.read(pad) for pad in lines})
                words[address] = {
                    pad: circuit.read(pad)
                    for circuit, images in ((core_3, IMAGE_PINS[:3]), (core_2, IMAGE_PINS[3:]))
                    for image in images
                    for pad in image
                }
                conflicts[address] = core_2.contentions() | core_3.contentions()
            run_clock(core_2)
    return RomReadout(roms, words, conflicts)


@pytest.mark.parametrize("code", range(32), ids=hex)
def test_load_code_activates_only_its_line(core_1: Circuit, code: int) -> None:
    """Check all load lines except the instruction strobe, which has its own test.

    Args:
        core_1: Board with idle inputs.
        code: Bus code of the loading component.
    """
    apply_levels(core_1, encode_load(code))
    observed = {pad: core_1.read(pad) for pad, _ in LOAD_LINES.values()}
    expected = {pad: (i == code) == level for i, (pad, level) in LOAD_LINES.items()}
    assert observed == expected


@pytest.mark.bug("BUG-007")
@pytest.mark.parametrize("is_clock_high", [False, True])
def test_load_code_activates_the_instruction_strobe(core_1: Circuit, is_clock_high: bool) -> None:
    """Check that the instruction strobe is low only for its own code.

    Args:
        core_1: Board with idle inputs.
        is_clock_high: Clock level during the check.
    """
    apply_levels(core_1, {NOT_CLOCK: not is_clock_high})
    active = []
    for code in range(32):
        apply_levels(core_1, encode_load(code))
        if core_1.read(LOAD_INSTRUCTION) is False:
            active.append(code)
    assert active == [LOAD_INSTRUCTION_CODE]


@pytest.mark.parametrize("code", range(32), ids=hex)
def test_drive_code_activates_only_its_line(core_1: Circuit, code: int) -> None:
    """Check all drive lines for one bus code.

    Args:
        core_1: Board with idle inputs.
        code: Bus code of the driving component.
    """
    apply_levels(core_1, encode_drive(code))
    observed = {pad: core_1.read(pad) for pad, _ in DRIVE_LINES.values()}
    expected = {pad: (i == code) == level for i, (pad, level) in DRIVE_LINES.items()}
    assert observed == expected


def test_instruction_register_loads_every_bit_at_the_rising_edge(core_1: Circuit) -> None:
    """Load all bytes and check that the register changes at the rising edge only.

    Args:
        core_1: Simulated core_1 board.
    """
    previous = 0
    failures = []
    for value in [*range(1, 256), 0]:
        apply_levels(core_1, encode_load(LOAD_INSTRUCTION_CODE) | split_bits(BUS, value))
        before = read_number(core_1, OPCODE)
        apply_levels(core_1, {NOT_CLOCK: False})
        after = read_number(core_1, OPCODE)
        apply_levels(core_1, {NOT_CLOCK: True})
        if (before, after) != (previous, value):
            failures.append((value, before, after))
        previous = value
    assert failures == []


def test_reset_clears_the_instruction_register(core_1: Circuit) -> None:
    """Check that reset works without a clock edge.

    Args:
        core_1: Simulated core_1 board.
    """
    apply_levels(core_1, encode_load(LOAD_INSTRUCTION_CODE) | split_bits(BUS, 0xFF))
    apply_levels(core_1, {NOT_CLOCK: False})
    assert read_number(core_1, OPCODE) == 0xFF
    apply_levels(core_1, {RESET: True})
    assert read_number(core_1, OPCODE) == 0


@pytest.mark.bug("BUG-007")
def test_instruction_register_holds_without_its_strobe(core_1: Circuit) -> None:
    """Clock the register with every other load code and changed bus data.

    Args:
        core_1: Simulated core_1 board.
    """
    apply_levels(core_1, split_bits(BUS, 0xFF))
    loaded = []
    for code in set(range(32)) - {LOAD_INSTRUCTION_CODE}:
        apply_levels(core_1, encode_load(code))
        run_clock(core_1)
        if read_number(core_1, OPCODE) != 0:
            loaded.append(code)
    assert loaded == []


@pytest.mark.bug("BUG-006")
def test_instruction_register_ignores_a_strobe_during_the_high_phase(core_1: Circuit) -> None:
    """Let the strobe of the next step arrive while the clock is high and the bus is stale.

    Args:
        core_1: Simulated core_1 board.
    """
    apply_levels(core_1, {NOT_CLOCK: False})
    apply_levels(core_1, split_bits(BUS, 0xFF))
    apply_levels(core_1, encode_load(LOAD_INSTRUCTION_CODE))
    assert read_number(core_1, OPCODE) == 0


@pytest.mark.parametrize(
    ("operations", "is_enabled"),
    [
        pytest.param("", True, id="reset"),
        pytest.param("wait", True, id="hold-enabled", marks=pytest.mark.bug("BUG-013")),
        pytest.param("enable", True, id="enable-enabled", marks=pytest.mark.bug("BUG-013")),
        pytest.param("disable", False, id="disable", marks=pytest.mark.bug("BUG-013")),
        pytest.param("disable wait wait", False, id="hold-disabled"),
        pytest.param("disable wait enable", True, id="enable"),
        pytest.param(
            "disable wait enable wait", True, id="stay-enabled", marks=pytest.mark.bug("BUG-013")
        ),
        pytest.param("disable wait reset", True, id="reset-disabled"),
    ],
)
def test_interrupt_enable_follows_the_microcode(
    core_1: Circuit, operations: str, is_enabled: bool
) -> None:
    """Apply control operations after a reset and check whether a request is accepted.

    Args:
        core_1: Board with idle inputs.
        operations: Operations separated by spaces, one clock each except for reset.
        is_enabled: Whether interrupts must be enabled afterwards.
    """
    lines = {"enable": NOT_INTERRUPT_ENABLE, "disable": NOT_INTERRUPT_DISABLE}
    for operation in operations.split():
        if operation == "reset":
            apply_levels(core_1, {RESET: True})
            apply_levels(core_1, {RESET: False})
            continue
        if operation in lines:
            apply_levels(core_1, {lines[operation]: False})
        run_clock(core_1)
        apply_levels(core_1, dict.fromkeys(lines.values(), True))
    assert core_1.read(NOT_INTERRUPT) is True
    apply_levels(core_1, {INTERRUPT_REQUEST: True})
    assert core_1.read(NOT_INTERRUPT) is not is_enabled


@pytest.mark.bug("BUG-014")
def test_interrupt_constant_reaches_the_bus(boards: dict[str, RawNetlist]) -> None:
    """Select the constant with all boards present except core_3, which drives the code lines.

    Args:
        boards: Unmodified boards.
    """
    circuit = Circuit({name: board for name, board in boards.items() if name != "C3"})
    apply_levels(circuit, encode_drive(INTERRUPT_CONSTANT_CODE) | encode_load(0))
    apply_levels(circuit, {NOT_CLOCK: True, RESET: True})
    assert circuit.read("BP.B29") is False
    assert read_number(circuit, BUS) == INTERRUPT_CONSTANT


@pytest.mark.bug("BUG-005")
@pytest.mark.parametrize("is_clock_high", [False, True])
def test_pulse_idles_low(core_2: Circuit, is_clock_high: bool) -> None:
    """Check the settled load pulse, because a high level keeps the counters loading.

    Args:
        core_2: Board with idle inputs.
        is_clock_high: Clock level during the check.
    """
    apply_levels(core_2, {NOT_CLOCK: not is_clock_high})
    assert core_2.read(PULSE) is False


@pytest.mark.bug("BUG-005")
@pytest.mark.parametrize(
    ("is_clock_high", "levels"), [(True, [False, True, False]), (False, [False])]
)
def test_pulse_follows_only_the_rising_edge(
    core_2: Circuit, is_clock_high: bool, levels: list[bool]
) -> None:
    """Check that a clock edge makes one pulse if it rises and none if it falls.

    Args:
        core_2: Board with idle inputs.
        is_clock_high: Clock level after the edge.
        levels: Expected successive levels.
    """
    apply_levels(core_2, {NOT_CLOCK: is_clock_high})
    assert trace_pulse(core_2, is_clock_high) == levels


def test_step_counter_counts_all_steps(core_2: Circuit) -> None:
    """Count through all 16 steps and around to zero.

    Args:
        core_2: Simulated core_2 board.
    """
    steps = [read_number(core_2, STEP)]
    for _ in range(17):
        run_clock(core_2)
        steps.append(read_number(core_2, STEP))
    assert steps == [*range(16), 0, 1]


def test_step_counter_clears_at_the_next_rising_edge(core_2: Circuit) -> None:
    """Check that the clear is synchronous and works from every step.

    Args:
        core_2: Simulated core_2 board.
    """
    observed = []
    for step in range(16):
        for _ in range(step):
            run_clock(core_2)
        apply_levels(core_2, {NOT_STEP_CLEAR: False})
        before = read_number(core_2, STEP)
        run_clock(core_2)
        observed.append((before, read_number(core_2, STEP)))
        apply_levels(core_2, {NOT_STEP_CLEAR: True})
    assert observed == [(step, 0) for step in range(16)]


def test_reset_clears_the_step_counter_without_a_clock(core_2: Circuit) -> None:
    """Check the asynchronous clear at a step with all bits set.

    Args:
        core_2: Simulated core_2 board.
    """
    for _ in range(15):
        run_clock(core_2)
    assert read_number(core_2, STEP) == 15
    apply_levels(core_2, {RESET: True})
    assert read_number(core_2, STEP) == 0


@pytest.mark.parametrize("line", [NOT_HALT, NOT_WAIT], ids=["halt", "wait"])
def test_step_counter_stops_and_continues(core_2: Circuit, line: str) -> None:
    """Hold the counter for several clocks and release it.

    Args:
        core_2: Board with idle inputs.
        line: Active-low input that stops the counter.
    """
    for _ in range(5):
        run_clock(core_2)
    apply_levels(core_2, {line: False})
    for _ in range(3):
        run_clock(core_2)
    held = read_number(core_2, STEP)
    apply_levels(core_2, {line: True})
    run_clock(core_2)
    assert (held, read_number(core_2, STEP)) == (5, 6)


def test_flag_register_loads_from_the_bus_and_reads_back(core_2: Circuit) -> None:
    """Move every byte through the register and check the ROM address lines.

    Args:
        core_2: Simulated core_2 board.
    """
    failures = []
    for value in range(256):
        load_flags(core_2, value)
        observed = read_flags(core_2), read_number(core_2, FLAGS)
        if observed != (value, value >> 5):
            failures.append((value, *observed))
    assert failures == []


@pytest.mark.parametrize("flags", range(8))
def test_flag_register_loads_from_the_alu(core_2: Circuit, flags: int) -> None:
    """Check the flag positions and the cleared low bits after an ALU operation.

    Args:
        core_2: Board with idle inputs.
        flags: Sign in bit 0, inverted carry in bit 1 and zero in bit 2.
    """
    load_flags(core_2, ~(flags << 5) & 0xFF)
    apply_levels(core_2, split_bits(ALU_FLAGS, flags) | {NOT_UPDATE_FLAGS: False})
    apply_levels(core_2, {NOT_CLOCK: False})
    apply_levels(core_2, {NOT_UPDATE_FLAGS: True})
    apply_levels(core_2, {NOT_CLOCK: True})
    assert read_flags(core_2) == flags << 5


def test_flag_register_holds_without_a_strobe(core_2: Circuit) -> None:
    """Clock the board with inverted data on both sources.

    Args:
        core_2: Simulated core_2 board.
    """
    load_flags(core_2, 0xA5)
    apply_levels(core_2, split_bits(BUS, 0x5A) | split_bits(ALU_FLAGS, 0b010))
    for _ in range(3):
        run_clock(core_2)
    apply_levels(core_2, dict.fromkeys(BUS))
    assert read_flags(core_2) == 0xA5


def test_flag_register_releases_the_bus(core_2: Circuit) -> None:
    """Check that no bus line is driven while the register is not selected.

    Args:
        core_2: Simulated core_2 board.
    """
    load_flags(core_2, 0xA5)
    assert [core_2.read(pad) for pad in BUS] == [None] * 8


@pytest.mark.bug("BUG-006")
@pytest.mark.parametrize("strobe", [NOT_LOAD_FLAGS, NOT_UPDATE_FLAGS], ids=["bus", "alu"])
def test_flag_register_ignores_a_strobe_during_the_high_phase(core_2: Circuit, strobe: str) -> None:
    """Let the strobe of the next step arrive while the clock is high and the data is stale.

    Args:
        core_2: Board with idle inputs.
        strobe: Active-low load line.
    """
    load_flags(core_2, 0)
    apply_levels(core_2, {NOT_CLOCK: False})
    apply_levels(core_2, split_bits(BUS, 0xFF) | split_bits(ALU_FLAGS, 0b111))
    apply_levels(core_2, {strobe: False})
    assert read_number(core_2, FLAGS) == 0


@pytest.mark.parametrize("is_interrupting", [False, True])
def test_interrupt_selects_the_other_rom_bank(core_2: Circuit, is_interrupting: bool) -> None:
    """Check that the bank select lines are complementary.

    Args:
        core_2: Board with idle inputs.
        is_interrupting: Whether an accepted interrupt is present.
    """
    apply_levels(core_2, {NOT_INTERRUPT: not is_interrupting})
    assert core_2.read(INTERRUPT) is is_interrupting


@pytest.mark.bug("BUG-002")
@pytest.mark.parametrize("number", range(1, 9))
def test_rom_write_enable_is_inactive(boards: dict[str, RawNetlist], number: int) -> None:
    """Check that /WE, pin 27 of the 28C256, is tied high.

    Args:
        boards: Unmodified boards.
        number: Number of the ROM.
    """
    board = boards["C3" if number <= 6 else "C2"]
    assert find_net(board.nets, f"TABLE{number}.27") == "VCC"


@pytest.mark.parametrize("bank", [0, 1], ids=["interrupt", "normal"])
@pytest.mark.parametrize("image", range(4))
def test_rom_contents_reach_the_backplane(readout: RomReadout, image: int, bank: int) -> None:
    """Compare the control lines of one ROM with its programmed image.

    Args:
        readout: Observed control lines and programmed images.
        image: Number of the control word byte.
        bank: Upper address bit, which is low during an interrupt.
    """
    rom = readout.roms[f"TABLE{2 * image + bank + 1}"]
    failures = []
    for address, levels in readout.words.items():
        if address // BANK_SIZE != bank:
            continue
        observed = {pad: levels[pad] for pad in IMAGE_PINS[image]}
        if observed != split_bits(IMAGE_PINS[image], rom[address % BANK_SIZE]):
            failures.append((f"{address:#06x}", observed))
    assert failures == []


def test_only_one_rom_bank_drives_the_control_lines(readout: RomReadout) -> None:
    """Check that no control line has two drivers in either bank.

    Args:
        readout: Observed register values.
    """
    assert {address: pins for address, pins in readout.conflicts.items() if pins} == {}


@pytest.mark.parametrize("bank", [0, 1], ids=["interrupt", "normal"])
def test_compiler_fields_reach_their_control_lines(
    readable_boards: dict[str, RawNetlist], compiler: ModuleType, bank: int
) -> None:
    """Fill the ROMs with one active compiler field at a time and look at all control lines.

    Args:
        readable_boards: Boards on which the ROMs can be read.
        compiler: Microcode compiler.
        bank: Upper address bit, which is low during an interrupt.
    """
    inactive = {pad: not level for pad, level in CONTROL_LINES.values()}
    failures = {}
    for (field, value), (pad, level) in CONTROL_LINES.items():
        argument = compiler.Component(value, value, field) if field.startswith("bus") else value
        word = compiler.code(**{field: argument})
        roms = {f"TABLE{i + 1}": bytes([word[i // 2]]) * BANK_SIZE for i in range(8)}
        circuit = Circuit({name: readable_boards[name] for name in ("C2", "C3")}, roms)
        apply_levels(circuit, {NOT_CLOCK: True, RESET: True, NOT_INTERRUPT: bool(bank)})
        observed = {pin: circuit.read(pin) for pin in inactive}
        if observed != inactive | {pad: level}:
            failures[field, value] = observed
    assert failures == {}
