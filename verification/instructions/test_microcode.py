from collections.abc import Iterator
from itertools import product

import pytest

from verification.computer import MICROCODE
from verification.isa import read_opcodes

SIGN = 1 << 8
NOT_CARRY = 1 << 9
ZERO = 1 << 10
NOT_INTERRUPT = 1 << 15
CONDITIONS = {
    "nz": (ZERO, 0),
    "z": (ZERO, ZERO),
    "nc": (NOT_CARRY, NOT_CARRY),
    "c": (NOT_CARRY, 0),
    "p": (SIGN, 0),
    "m": (SIGN, SIGN),
}
TRANSFER_CYCLES = {
    "j{}-[word]": (9, 5),
    "j{}x": (5, 3),
    "c{}-[word]": (13, 5),
    "r{}": (8, 3),
}
UNCONDITIONAL_CYCLES = {"jmp-[word]": 9, "jmpx": 5, "call-[word]": 13, "ret": 8}
OPERATION_CYCLES = {
    **dict.fromkeys(("add", "sub", "nand", "xor", "nor", "adc", "sbb", "cmp"), 6),
    **dict.fromkeys(("addi", "subi", "nandi", "xori", "nori", "adci", "sbbi", "cmpi"), 8),
    **dict.fromkeys(("inc", "dec", "icc", "dcb", "not"), 5),
    **dict.fromkeys(("shl", "shr", "inte", "intd"), 4),
    **{"nop": 3, "inth": 11, "ldx": 6, "stx": 6, "push": 6, "pop": 7},
}
WORD_CYCLES = {"push": 7, "pop": 8, "mov": 5}
OPCODES = read_opcodes()
MEMORY = 0x01
INSTRUCTION = 0x0F
CONSTANT = 0x0F
FLAG_CONTEXTS = [sum(bits) for bits in product((0, SIGN), (0, NOT_CARRY), (0, ZERO))]


@pytest.fixture(scope="module")
def roms() -> list[bytes]:
    """Read the four generated microcode images."""
    return [(MICROCODE / f"rom{i}.bin").read_bytes() for i in range(4)]


def find_cycles(mnemonic: str, flags: int) -> int:
    """Look up the documented duration of an instruction, including the next fetch.

    Args:
        mnemonic: Generated mnemonic, except hlt.
        flags: Flag bits of the ROM address.

    Returns:
        Number of clocks according to docs/architecture/isa.md.
    """
    for (condition, (mask, level)), (pattern, cycles) in product(
        CONDITIONS.items(), TRANSFER_CYCLES.items()
    ):
        if mnemonic == pattern.format(condition):
            return cycles[flags & mask != level]
    if mnemonic in UNCONDITIONAL_CYCLES:
        return UNCONDITIONAL_CYCLES[mnemonic]
    operation, *operands = mnemonic.split("-")
    if operation in ("ld", "st"):
        return 10
    if operation == "ldi":
        return 6 if operands[1] == "[byte]" else 7
    is_word = bool({"x", "y", "z", "sp", "pc"} & set(operands))
    if operation == "mov":
        return WORD_CYCLES["mov"] if is_word else 4
    return WORD_CYCLES[operation] if is_word else OPERATION_CYCLES[operation]


def read_transfers(roms: list[bytes], address: int) -> Iterator[tuple[int, int, bool]]:
    """Follow the steps of an instruction until it clears the step counter.

    Args:
        roms: Four microcode images.
        address: ROM address of the first step.

    Yields:
        Codes of the driver and the loaded component, and whether PC increments.
    """
    for step in range(16):
        first, second, third, _ = (rom[address | step << 11] for rom in roms)
        drive = (first >> 3 & 1) | (second >> 2 & 1) << 1 | (second >> 1 & 1) << 2
        drive |= (second & 1) << 3 | (~third >> 3 & 1) << 4
        load = (first >> 2 & 1) | (first >> 1 & 1) << 1 | (first & 1) << 2
        load |= (first >> 7) << 3 | (~third >> 4 & 1) << 4
        yield drive, load, bool(second >> 5 & 1)
        if not second >> 7:
            return


@pytest.mark.parametrize("mnemonic", sorted(OPCODES.keys() - {"hlt"}))
def test_instruction_takes_the_documented_cycles_and_fetches_the_next(
    roms: list[bytes], mnemonic: str
) -> None:
    """Compare the length with the ISA document, where the last step fetches the next opcode.

    Args:
        roms: Four microcode images.
        mnemonic: Instruction to check.
    """
    for flags in FLAG_CONTEXTS:
        steps = list(read_transfers(roms, OPCODES[mnemonic] | flags | NOT_INTERRUPT))
        assert len(steps) == find_cycles(mnemonic, flags)
        assert steps[-1] == (MEMORY, INSTRUCTION, True)


@pytest.mark.parametrize("mnemonic", sorted(OPCODES.keys() - {"hlt", "inth"}))
def test_instruction_accepts_an_interrupt_in_its_first_fetch_step(
    roms: list[bytes], mnemonic: str
) -> None:
    """Check that a request replaces the three fetch steps by a load of the interrupt opcode.

    Args:
        roms: Four microcode images.
        mnemonic: Instruction to check.
    """
    for flags in FLAG_CONTEXTS:
        steps = list(read_transfers(roms, OPCODES[mnemonic] | flags))
        undisturbed = list(read_transfers(roms, OPCODES[mnemonic] | flags | NOT_INTERRUPT))
        assert steps == [*undisturbed[:-3], (CONSTANT, INSTRUCTION, False)]


def test_interrupt_entry_ignores_the_request(roms: list[bytes]) -> None:
    """Check that the first handler instruction is fetched while the request is still active.

    Args:
        roms: Four microcode images.
    """
    for flags in FLAG_CONTEXTS:
        address = OPCODES["inth"] | flags
        assert list(read_transfers(roms, address)) == list(
            read_transfers(roms, address | NOT_INTERRUPT)
        )
