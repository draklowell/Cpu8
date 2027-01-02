import csv
import subprocess
from pathlib import Path

import pytest

from dragonfly import ROOT

TOOLCHAIN = ROOT / "asm_toolchain"
MICROCODE_TABLE = ROOT / "microcode" / "bin" / "table.csv"


@pytest.fixture(scope="module")
def binaries(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build the assembler and linker once in an isolated directory."""
    build = tmp_path_factory.mktemp("asm")
    subprocess.run(["make", "asm", f"BUILD_DIR={build}"], cwd=ROOT, check=True)
    return build / "asm_toolchain" / "bin"


def assemble(binaries: Path, source: str, output: Path) -> subprocess.CompletedProcess[str]:
    """Assemble source as a flat ROM or relocatable object based on the output suffix.

    Args:
        binaries: Directory containing cpua.
        source: Assembly text without preprocessor directives.
        output: Destination file with a .bin or .o suffix.

    Returns:
        The assembler exit status and diagnostics.
    """
    path = output.with_suffix(".s")
    path.write_text(source)
    options = ["--object"] if output.suffix == ".o" else []
    return subprocess.run(
        [binaries / "cpua", "--no-preprocess", *options, path, output],
        capture_output=True,
        text=True,
    )


def test_table_matches_microcode() -> None:
    """Check the assembler opcodes, mnemonics and both cycle counts."""
    table = TOOLCHAIN / "src" / "tools" / "table.csv"
    assert table.read_text() == MICROCODE_TABLE.read_text()


@pytest.mark.parametrize("word", [0, 0xDD, 0xFF, 0x100, 0x1234, 0xFFFF])
def test_all_encodings(binaries: Path, tmp_path: Path, word: int) -> None:
    """Check instruction widths, register order and big-endian operands for every opcode."""
    lines = []
    expected = bytearray()
    with MICROCODE_TABLE.open(newline="") as table:
        for row in csv.DictReader(table):
            mnemonic, *args = row["mnemonic"].split("-")
            expected.append(int(row["hexOpcode"], 16))
            if "[word]" in args:
                literal = f"0x{word:04x}"
                args[args.index("[word]")] = f"[{literal}]" if mnemonic in ("ld", "st") else literal
                expected.extend(word.to_bytes(2, "big"))
            elif "[byte]" in args:
                args[args.index("[byte]")] = str(word & 0xFF)
                expected.append(word & 0xFF)
            lines.append(mnemonic + " " + ", ".join(args))

    rom = tmp_path / "all.bin"
    assemble(binaries, "\n".join(lines), rom).check_returncode()
    assert rom.read_bytes() == expected.ljust(16384, b"\xff")


@pytest.mark.parametrize(
    ("source", "error"),
    [
        ("mov ac, ac", "invalid operands"),
        ("mov sp, pc", "invalid operands"),
        ("ld z, [0x1234]", "invalid operands"),
        ("st [0x1234], x", "invalid operands"),
        ("ldi pc, 1", "invalid operands"),
        ("ldi zl, target\ntarget: hlt", "invalid operands"),
        ("ldi ac, 256", "does not fit"),
        ("addi 256", "does not fit"),
        ("ldi ac, 4294967297", "out of range"),
        ("ld ac, [0x100001234]", "out of range"),
        (f".word 0b{1 << 32:b}", "out of range"),
        (r'.ascii "bad\q"', "unsupported escape"),
    ],
)
def test_invalid_source(binaries: Path, tmp_path: Path, source: str, error: str) -> None:
    """Reject invalid source before writing an object file."""
    obj = tmp_path / "invalid.o"
    result = assemble(binaries, source, obj)
    assert result.returncode != 0
    assert error in result.stderr
    assert not obj.exists()


def test_inline_labels_and_strings(binaries: Path, tmp_path: Path) -> None:
    """Relocate inline labels across sections and preserve escaped bytes."""
    source = r"""
.global main
main: LDI Z, 0x00DD
jmp done
.byte "A", 0x42
done: ld ac, [message]
hlt
.rodata
message: .ascii "Hi\n"
.asciz "a\"b"
.word done
"""
    obj = tmp_path / "labels.o"
    rom = tmp_path / "labels.bin"
    assemble(binaries, source, obj).check_returncode()
    subprocess.run([binaries / "cpul", rom, obj, "--rom-size", "0"], check=True)
    assert rom.read_bytes() == bytes.fromhex("13 00 dd 75 00 08 41 42 04 00 0c dd") + (
        b'Hi\na"b\x00\x00\x08'
    )
