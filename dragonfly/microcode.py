from dataclasses import dataclass
from pathlib import Path

from dragonfly.comparison import Finding


@dataclass(frozen=True)
class Instruction:
    """An opcode row in a selected instruction table.

    Attributes:
        source: Table that supplied the metadata.
        opcode: Numeric byte from the decimal and hexadecimal columns.
        mnemonic: Exact spelling in the selected table.
        min_cycles: Declared minimum execution cycles.
        max_cycles: Declared maximum execution cycles.
    """

    source: Path
    opcode: int
    mnemonic: str
    min_cycles: int
    max_cycles: int


def inspect_instruction(opcode: int, *, table: Path) -> Instruction:
    """Look up an opcode in one explicit instruction table.

    Args:
        opcode: Instruction byte.
        table: Generated, assembler or emulator CSV file.

    Returns:
        The unique matching row and its source.

    TODO:
        Reuse the CSV column conventions and check both opcode encodings for agreement.
    """
    raise NotImplementedError("inspect_instruction")


def generate_microcode(output: Path) -> tuple[Path, ...]:
    """Generate ROMs, EEPROM tables and metadata in a new directory.

    Args:
        output: Explicit destination for the complete artifact set.

    Returns:
        Published paths in filename order.

    TODO:
        Isolate the existing generator, validate its outputs and publish them together.
    """
    raise NotImplementedError("generate_microcode")


def decode_microcode(word: bytes, *, components: Path) -> dict[str, int | str]:
    """Decode one control word using its component map.

    Args:
        word: Bytes ordered by logical ROM index.
        components: Matching components.json descriptor.

    Returns:
        Named control fields and resolved reader and writer identifiers.

    TODO:
        Invert compiler.code bit packing and active-low fields against checked vectors.
    """
    raise NotImplementedError("decode_microcode")


def inspect_microcode(
    directory: Path, opcode: int, *, sign: bool, carry: bool, zero: bool, interrupt: bool
) -> dict[int, bytes]:
    """Read the stored control sequence for a concrete flag context.

    Args:
        directory: Generated ROM set.
        opcode: Instruction byte.
        sign: Sign flag.
        carry: Carry flag before address inversion.
        zero: Zero flag.
        interrupt: Interrupt input before address inversion.

    Returns:
        Logical ROM addresses mapped to raw words in microstep order.

    TODO:
        Use the compiler context layout and collect one byte per logical ROM.
    """
    raise NotImplementedError("inspect_microcode")


def validate_microcode(directory: Path, *, instruction_table: Path) -> list[Finding]:
    """Check generated images and their instruction metadata for consistency.

    Args:
        directory: Generated ROMs, physical tables, CSV and component map.
        instruction_table: Independently selected assembler or emulator CSV.

    Returns:
        File, opcode and address findings in stable order.

    TODO:
        Check sizes, table halves, selector IDs, opcode coverage and cycle ranges.
    """
    raise NotImplementedError("validate_microcode")
