import csv
from itertools import product
from pathlib import Path

import pytest

MICROCODE = Path(__file__).resolve().parents[1] / "microcode" / "bin"
MNEMONICS = ["cmp-ac", "cmp-xh", "cmp-yl", "cmp-yh", "cmp-zl", "cmp-zh", "cmpi-[byte]"]
SUBTRACT_SELECTION = 0x6


@pytest.fixture(scope="module")
def opcodes() -> dict[str, int]:
    """Map each generated mnemonic to its opcode."""
    with (MICROCODE / "table.csv").open() as table:
        return {row["mnemonic"]: int(row["decOpcode"]) for row in csv.DictReader(table)}


@pytest.fixture(scope="module")
def roms() -> list[bytes]:
    """Read the four generated control ROMs."""
    return [(MICROCODE / f"rom{i}.bin").read_bytes() for i in range(4)]


@pytest.mark.parametrize("mnemonic", MNEMONICS)
def test_compare_subtracts_without_borrow(
    mnemonic: str, opcodes: dict[str, int], roms: list[bytes]
) -> None:
    """Check the ALU controls and flags of a compare in every flag and interrupt context."""
    alu_step = 4 if mnemonic.startswith("cmpi") else 2
    carry_inputs = set()
    for flags, interrupt in product(range(8), range(2)):
        address = opcodes[mnemonic] | flags << 8 | alu_step << 11 | interrupt << 15
        low, middle, high = (rom[address] for rom in roms[:3])
        selection = (
            middle >> 4 & 1 | (middle >> 3 & 1) << 1 | (high >> 2 & 1) << 2 | (high >> 1 & 1) << 3
        )
        assert low >> 4 & 1 == 0
        assert low >> 6 & 1 == 0
        assert selection == SUBTRACT_SELECTION
        carry_inputs.add(1 - (low >> 5 & 1))

    assert len(carry_inputs) == 1
    carry_input = carry_inputs.pop()
    for a, b in product(range(256), repeat=2):
        total = a + (b ^ 0xFF) + carry_input
        assert total & 0xFF == (a - b) & 0xFF
        assert (total > 0xFF) == (a >= b)
