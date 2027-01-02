import csv
from itertools import product

import pytest
from config import INIT_TICKS, MODULES, STARTUP_TICKS
from simulator.base import State
from simulator.engine.loader import load
from simulator.simulation import SimulationEngine

from dragonfly import ROOT

MICROCODE_DIR = ROOT / "microcode" / "bin"
STACK_POINTER_INCREMENT = 0x80
STEP_CLEAR = 0x80
BYTE_POPS = ["pop-ac", "pop-xh", "pop-yl", "pop-yh", "pop-fr", "pop-zl", "pop-zh"]
WORD_POPS = ["pop-x", "pop-y", "pop-z", "ret"]
CLOCK_PHASE_TICKS = 20
MAX_CYCLES = 100
STACK_TOP = 0xFFFE


@pytest.fixture(scope="module")
def opcodes() -> dict[str, int]:
    """Map generated mnemonics to opcodes."""
    with (MICROCODE_DIR / "table.csv").open() as file:
        return {row["mnemonic"]: int(row["decOpcode"]) for row in csv.DictReader(file)}


@pytest.fixture(scope="module")
def roms() -> list[bytes]:
    """Read the four generated microcode ROM images."""
    return [(MICROCODE_DIR / f"rom{i}.bin").read_bytes() for i in range(4)]


def count_stack_pointer_increments(roms: list[bytes], opcode: int, context: int) -> int:
    """Count the stack pointer increments of an instruction in one context.

    Args:
        roms: Four microcode ROM images.
        opcode: Instruction opcode.
        context: Flag and interrupt bits of the ROM address.

    Returns:
        Number of steps that increment the stack pointer, up to the step that clears the counter.
    """
    increments = 0
    for step in range(16):
        address = opcode | context | step << 11
        increments += bool(roms[2][address] & STACK_POINTER_INCREMENT)
        if not roms[1][address] & STEP_CLEAR:
            break
    return increments


@pytest.mark.parametrize(
    ("mnemonic", "size"),
    [(mnemonic, 1) for mnemonic in BYTE_POPS] + [(mnemonic, 2) for mnemonic in WORD_POPS],
)
def test_pop_increments_stack_pointer_once_per_byte(
    roms: list[bytes], opcodes: dict[str, int], mnemonic: str, size: int
) -> None:
    """Move the stack pointer by the popped size in every flag and interrupt context."""
    for flags, interrupt in product(range(8), range(2)):
        context = flags << 8 | interrupt << 15
        assert count_stack_pointer_increments(roms, opcodes[mnemonic], context) == size


def test_simulator_returns_after_byte_pop(opcodes: dict[str, int]) -> None:
    """Return from a subroutine that pushes and pops one byte."""
    main = [
        *[opcodes["ldi-sp-[word]"], *STACK_TOP.to_bytes(2)],
        *[opcodes["ldi-ac-[byte]"], 0x42],
        *[opcodes["call-[word]"], 0x00, 0x0B],
        *[opcodes["ldi-ac-[byte]"], 0x99],
        opcodes["hlt"],
    ]
    subroutine = [opcodes["push-ac"], opcodes["pop-xh"], opcodes["ret"]]

    modules = [(str(ROOT / "simulator" / path), name) for path, name in MODULES]
    engine = SimulationEngine(load(modules, str(MICROCODE_DIR)), bytes(main + subroutine))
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

    stack_pointer = sum(
        chunk.variables[f"SP:{counter}"]["Q"] << (4 * i)
        for i, counter in enumerate(["U4", "U5", "U2", "U3"])
    )
    assert chunk.network_states[halt_network] == State.LOW
    assert stack_pointer == STACK_TOP
    assert chunk.variables["REG:XL1"]["Q"] == 0x99
    assert chunk.variables["REG:XH1"]["Q"] == 0x42
