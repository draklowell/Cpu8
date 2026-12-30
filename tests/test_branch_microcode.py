import csv

import pytest
from config import INIT_TICKS, MODULES, STARTUP_TICKS
from simulator.base import State
from simulator.engine.loader import load
from simulator.simulation import SimulationEngine

from dragonfly import ROOT

MICROCODE_DIR = ROOT / "microcode" / "bin"
INCREMENT_STEP = (0x30, 0xE0, 0x18, 0x03)
CLOCK_PHASE_TICKS = 20
MAX_CYCLES = 100
UNTAKEN_FLAGS = {
    "nz": (10, 1),
    "z": (10, 0),
    "nc": (9, 0),
    "c": (9, 1),
    "p": (8, 1),
    "m": (8, 0),
}


@pytest.fixture(scope="module")
def opcodes() -> dict[str, int]:
    """Map generated mnemonics to opcodes."""
    with (MICROCODE_DIR / "table.csv").open() as file:
        return {row["mnemonic"]: int(row["decOpcode"]) for row in csv.DictReader(file)}


@pytest.fixture(scope="module")
def roms() -> list[bytes]:
    """Read the four generated microcode ROM images."""
    return [(MICROCODE_DIR / f"rom{i}.bin").read_bytes() for i in range(4)]


def read_steps(roms: list[bytes], opcode: int, context: int, count: int) -> list[tuple[int, ...]]:
    """Read the first control words of an instruction in one context.

    Args:
        roms: Four microcode ROM images.
        opcode: Instruction opcode.
        context: Flag and interrupt bits of the ROM address.
        count: Number of steps to read.

    Returns:
        One tuple with four ROM bytes for each step.
    """
    return [tuple(rom[opcode | context | (step << 11)] for rom in roms) for step in range(count)]


def list_untaken_contexts(condition: str) -> list[int]:
    """List the ROM address contexts in which a condition is false.

    Args:
        condition: Condition suffix of the mnemonic.

    Returns:
        Flag and interrupt bits of the ROM address for every matching context.
    """
    bit, value = UNTAKEN_FLAGS[condition]
    contexts = [(flags << 8) | (interrupt << 15) for flags in range(8) for interrupt in range(2)]
    return [context for context in contexts if (context >> bit) & 1 == value]


@pytest.mark.parametrize("condition", UNTAKEN_FLAGS)
@pytest.mark.parametrize("prefix", ["j", "c"])
def test_untaken_branch_skips_operand(
    roms: list[bytes], opcodes: dict[str, int], prefix: str, condition: str
) -> None:
    """Advance the program counter twice before the next instruction fetch."""
    opcode = opcodes[f"{prefix}{condition}-[word]"]
    for context in list_untaken_contexts(condition):
        fetch = read_steps(roms, opcodes["nop"], context, 3)
        assert read_steps(roms, opcode, context, 5) == [INCREMENT_STEP, INCREMENT_STEP, *fetch]


@pytest.mark.parametrize("condition", UNTAKEN_FLAGS)
@pytest.mark.parametrize("template", ["j{}x", "r{}"])
def test_untaken_branch_without_operand(
    roms: list[bytes], opcodes: dict[str, int], template: str, condition: str
) -> None:
    """Fetch the next instruction directly when there is no operand to skip."""
    opcode = opcodes[template.format(condition)]
    for context in list_untaken_contexts(condition):
        fetch = read_steps(roms, opcodes["nop"], context, 3)
        assert read_steps(roms, opcode, context, 3) == fetch


def test_simulator_continues_after_untaken_operands(opcodes: dict[str, int]) -> None:
    """Run every untaken jump and call with an operand that halts the CPU if executed."""
    halt = opcodes["hlt"]
    program = bytearray()
    for flags, conditions in [(0x00, ["z", "nc", "m"]), (0xFF, ["nz", "c", "p"])]:
        program += bytes([opcodes["ldi-fr-[byte]"], flags])
        for prefix in ["j", "c"]:
            for condition in conditions:
                program += bytes([opcodes[f"{prefix}{condition}-[word]"], halt, halt])
    program += bytes([opcodes["ldi-ac-[byte]"], 0x5A, halt])

    modules = [(str(ROOT / "simulator" / path), name) for path, name in MODULES]
    engine = SimulationEngine(load(modules, str(MICROCODE_DIR)), bytes(program))
    halt_network = engine.get_component_pins()["I:PAD2"]["N_HALT"]
    engine.set_power(True)
    engine.set_component_variable("I:PAD2", "WAIT", 0)
    engine.set_component_variable("I:PAD2", "RESET", 1)
    for _ in range(INIT_TICKS):
        engine.tick()
    engine.set_component_variable("I:PAD2", "RESET", 0)
    for _ in range(STARTUP_TICKS):
        chunk = engine.tick()

    for _ in range(MAX_CYCLES):
        for clock in [0, 1]:
            engine.set_component_variable("I:PAD2", "CLOCK", clock)
            for _ in range(CLOCK_PHASE_TICKS):
                chunk = engine.tick()
        if chunk.network_states[halt_network] == State.LOW:
            break

    program_counter = sum(
        chunk.variables[f"PC:{counter}"]["Q"] << (4 * i)
        for i, counter in enumerate(["U4", "U5", "U2", "U3"])
    )
    assert chunk.network_states[halt_network] == State.LOW
    assert program_counter == len(program)
    assert chunk.variables["REG:XL1"]["Q"] == 0x5A
