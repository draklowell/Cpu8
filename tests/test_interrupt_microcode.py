import csv
from itertools import product

import pytest

from dragonfly import ROOT

MICROCODE_DIR = ROOT / "microcode" / "bin"
VECTOR_PAGE = 0x1C
VECTOR_STEPS = range(4, 8)
MEMORY = 0x01
PROGRAM_COUNTER_HIGH = 0x04
PROGRAM_COUNTER_LOW = 0x05
INTERRUPT_CONSTANT = 0x0F
ADDRESS_HIGH = 0x10
ADDRESS_LOW = 0x11
INTERRUPT_CODE = 0x11


@pytest.fixture(scope="module")
def opcode() -> int:
    """Read the opcode of the interrupt entry instruction."""
    with (MICROCODE_DIR / "table.csv").open() as file:
        opcodes = {row["mnemonic"]: int(row["decOpcode"]) for row in csv.DictReader(file)}
    return opcodes["inth"]


@pytest.fixture(scope="module")
def roms() -> list[bytes]:
    """Read the four generated microcode ROM images."""
    return [(MICROCODE_DIR / f"rom{i}.bin").read_bytes() for i in range(4)]


def decode_transfer(roms: list[bytes], address: int) -> tuple[int, int, int]:
    """Decode the bus transfer of one control word.

    Args:
        roms: Four microcode ROM images.
        address: ROM address of the control word.

    Returns:
        Code of the bus target, code of the bus driver and the address register increment.
    """
    first, second, third, fourth = (rom[address] for rom in roms)
    target = (
        first >> 2 & 1
        | (first >> 1 & 1) << 1
        | (first & 1) << 2
        | (first >> 7 & 1) << 3
        | (1 - (third >> 4 & 1)) << 4
    )
    driver = (
        first >> 3 & 1
        | (second >> 2 & 1) << 1
        | (second >> 1 & 1) << 2
        | (second & 1) << 3
        | (1 - (third >> 3 & 1)) << 4
    )
    return target, driver, fourth >> 3 & 1


@pytest.mark.parametrize("interrupt_code", [0x00, 0x10, 0xFE])
def test_interrupt_entry_loads_big_endian_vector(
    roms: list[bytes], opcode: int, interrupt_code: int
) -> None:
    """Load the program counter from two consecutive bytes in every flag and interrupt context."""
    vector_address = VECTOR_PAGE << 8 | interrupt_code
    memory = {vector_address: 0x12, vector_address + 1: 0x34}

    for flags, interrupt in product(range(8), range(2)):
        registers = {
            ADDRESS_HIGH: 0,
            ADDRESS_LOW: 0,
            PROGRAM_COUNTER_HIGH: 0,
            PROGRAM_COUNTER_LOW: 0,
        }
        for step in VECTOR_STEPS:
            target, driver, increment = decode_transfer(
                roms, opcode | flags << 8 | step << 11 | interrupt << 15
            )
            address = registers[ADDRESS_HIGH] << 8 | registers[ADDRESS_LOW]
            bus = {
                INTERRUPT_CODE: interrupt_code,
                INTERRUPT_CONSTANT: VECTOR_PAGE,
                MEMORY: memory.get(address, 0),
            }
            registers[target] = bus[driver]
            if increment:
                registers[ADDRESS_HIGH], registers[ADDRESS_LOW] = (address + 1).to_bytes(2)

        assert registers[PROGRAM_COUNTER_HIGH] == 0x12
        assert registers[PROGRAM_COUNTER_LOW] == 0x34
