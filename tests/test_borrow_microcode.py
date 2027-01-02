import csv
from itertools import product

import pytest

from dragonfly import ROOT

MICROCODE_DIR = ROOT / "microcode" / "bin"
SUBTRACT_SELECTION = 0x6
DECREMENT_SELECTION = 0xF
REGISTERS = ["ac", "xh", "yl", "yh", "zl", "zh"]
SUBTRACTIONS = [(f"sbb-{register}", 2) for register in REGISTERS] + [("sbbi-[byte]", 4)]
DECREMENTS = [(f"dcb-{register}", 1) for register in REGISTERS]


@pytest.fixture(scope="module")
def opcodes() -> dict[str, int]:
    """Map generated mnemonics to opcodes."""
    with (MICROCODE_DIR / "table.csv").open() as file:
        return {row["mnemonic"]: int(row["decOpcode"]) for row in csv.DictReader(file)}


@pytest.fixture(scope="module")
def roms() -> list[bytes]:
    """Read the four generated microcode ROM images."""
    return [(MICROCODE_DIR / f"rom{i}.bin").read_bytes() for i in range(4)]


def read_carry_inputs(roms: list[bytes], opcode: int, step: int, selection: int) -> dict[int, int]:
    """Read the ALU carry input of an instruction for both states of the carry flag.

    Args:
        roms: Four microcode ROM images.
        opcode: Instruction opcode.
        step: Step that uses the ALU.
        selection: Expected ALU function selection.

    Returns:
        Carry flag mapped to the carry input, which is 1 when the ALU adds one.
    """
    carry_inputs = {}
    for sign, carry, zero, interrupt in product(range(2), repeat=4):
        flags = sign | (1 - carry) << 1 | zero << 2
        address = opcode | flags << 8 | step << 11 | interrupt << 15
        low, middle, high = (rom[address] for rom in roms[:3])
        assert low >> 4 & 1 == 0
        assert low >> 6 & 1 == 0
        assert selection == (
            middle >> 4 & 1 | (middle >> 3 & 1) << 1 | (high >> 2 & 1) << 2 | (high >> 1 & 1) << 3
        )
        carry_input = 1 - (low >> 5 & 1)
        assert carry_inputs.setdefault(carry, carry_input) == carry_input
    return carry_inputs


@pytest.mark.parametrize(("mnemonic", "step"), SUBTRACTIONS)
def test_subtract_with_borrow(
    roms: list[bytes], opcodes: dict[str, int], mnemonic: str, step: int
) -> None:
    """Subtract one more only when the carry flag reports a borrow from the lower byte."""
    carry_inputs = read_carry_inputs(roms, opcodes[mnemonic], step, SUBTRACT_SELECTION)
    for carry, a, b in product(range(2), range(256), range(256)):
        total = a + (b ^ 0xFF) + carry_inputs[carry]
        expected = a - b - (1 - carry)
        assert total & 0xFF == expected & 0xFF
        assert (total > 0xFF) == (expected >= 0)


@pytest.mark.parametrize(("mnemonic", "step"), DECREMENTS)
def test_decrement_with_borrow(
    roms: list[bytes], opcodes: dict[str, int], mnemonic: str, step: int
) -> None:
    """Decrement only when the carry flag reports a borrow from the lower byte."""
    carry_inputs = read_carry_inputs(roms, opcodes[mnemonic], step, DECREMENT_SELECTION)
    for carry, a in product(range(2), range(256)):
        total = a + 0xFF + carry_inputs[carry]
        expected = a - (1 - carry)
        assert total & 0xFF == expected & 0xFF
        assert (total > 0xFF) == (expected >= 0)
