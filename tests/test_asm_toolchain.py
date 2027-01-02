import csv
import struct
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


def test_repeated_line_markers(binaries: Path, tmp_path: Path) -> None:
    """Keep text directives in program order when source coordinates repeat."""
    source = """# 1 "shared.s"
.text
nop
# 1 "shared.s"
.byte 0x12
hlt
"""
    rom = tmp_path / "markers.bin"
    assemble(binaries, source, rom).check_returncode()
    assert rom.read_bytes()[:3] == bytes.fromhex("00 12 dd")


@pytest.mark.parametrize("comment", [";", "//"])
@pytest.mark.parametrize("newline", ["\r", "\n", "\r\n"])
def test_comment_endings(binaries: Path, tmp_path: Path, comment: str, newline: str) -> None:
    """Keep instructions after comments for every supported line ending."""
    rom = tmp_path / "comments.bin"
    assemble(binaries, f"nop {comment} first{newline}hlt{newline}", rom).check_returncode()
    assert rom.read_bytes()[:2] == bytes.fromhex("00 dd")


@pytest.mark.parametrize("section", ["text", "code", "data", "rodata", "bss"])
def test_section_operands(binaries: Path, tmp_path: Path, section: str) -> None:
    """Reject stray operands on section switches at the directive's source location."""
    obj = tmp_path / "section.o"
    result = assemble(binaries, f".{section} hlt", obj)
    assert result.returncode == 1
    assert result.stderr == (
        f"Assembler error at {obj.with_suffix('.s')}:1:1 -> .{section} takes no arguments\n"
    )
    assert not obj.exists()


def test_symbol_offsets(binaries: Path) -> None:
    """Check returned and stored offsets with and without a prior declaration."""
    build = binaries.parent
    subprocess.run(["cmake", "--build", build, "--target", "test_symbol_table"], check=True)
    subprocess.run([build / "test_symbol_table"], check=True)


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
        (".bss\n.res 4294967295\n.res 1", ".bss"),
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


@pytest.mark.parametrize(
    ("directive", "message"),
    [
        (".byte label", "expected number or string in .byte"),
        (".byte 256", "value 0x100 is out of range for .byte"),
        (".word 65536", "value 0x10000 is out of range for .word"),
    ],
)
def test_directive_error(binaries: Path, tmp_path: Path, directive: str, message: str) -> None:
    """Keep the source location and distinguish malformed operands from overflow."""
    obj = tmp_path / "directive.o"
    result = assemble(binaries, f".text\n{directive}", obj)
    assert result.returncode == 1
    assert result.stderr == f"Assembler error at {obj.with_suffix('.s')}:2:1 -> {message}\n"
    assert not obj.exists()


@pytest.mark.parametrize(
    ("option", "value", "message"),
    [
        ("--rom-size", "16x", "Invalid numeric value"),
        ("--rom-fill", "-1x", "Invalid numeric value"),
        ("--rom-size", "4294967296", "Numeric value out of range"),
        ("--rom-fill", "0x100", "ROM fill byte out of range (0-255)"),
    ],
)
def test_linker_option_error(
    binaries: Path, tmp_path: Path, option: str, value: str, message: str
) -> None:
    """Reject invalid ROM options before trying to read the object."""
    result = subprocess.run(
        [binaries / "cpul", tmp_path / "out.bin", tmp_path / "in.o", option, value],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert result.stderr == f"{message}: '{value}'\n"


def test_invalid_object(binaries: Path, tmp_path: Path) -> None:
    """Report invalid object headers in both the linker and the object dumper."""
    obj = tmp_path / "invalid.o"
    obj.write_bytes(bytes(12))
    rom = tmp_path / "out.bin"
    link = subprocess.run([binaries / "cpul", rom, obj], capture_output=True, text=True)
    assert link.returncode == 1
    assert link.stderr == f"Link error: Invalid object file magic in {obj}\n"
    assert not rom.exists()
    dump = subprocess.run([binaries / "cpu_objdump", obj], capture_output=True, text=True)
    assert dump.returncode == 1
    assert dump.stderr == "Error: Invalid magic number in object file\n"


@pytest.mark.parametrize("section", [".text", ".data", ".rodata"])
def test_undefined_local_word(binaries: Path, tmp_path: Path, section: str) -> None:
    """Reject undefined local word operands before the assembler writes an object."""
    obj = tmp_path / "missing.o"
    result = assemble(binaries, f"{section}\n.word target", obj)
    assert result.returncode == 1
    assert ":2:1 -> undefined symbol 'target'" in result.stderr
    assert not obj.exists()


def test_forward_word_bindings(binaries: Path, tmp_path: Path) -> None:
    """Resolve forward local definitions and external declarations in a word list."""
    caller = tmp_path / "caller.o"
    provider = tmp_path / "provider.o"
    rom = tmp_path / "image.bin"
    source = ".global main\nmain: hlt\n.rodata\n.word local, target\nlocal: .byte 8\n.extern target"
    assemble(binaries, source, caller).check_returncode()
    assemble(binaries, ".global target\ntarget: nop", provider).check_returncode()
    subprocess.run([binaries / "cpul", rom, caller, provider, "--rom-size", "0"], check=True)
    assert rom.read_bytes() == bytes.fromhex("dd 00 00 06 00 01 08")


def test_duplicate_global_definition(binaries: Path, tmp_path: Path) -> None:
    """Reject duplicate strong definitions even when both objects are identical."""
    obj = tmp_path / "main.o"
    rom = tmp_path / "image.bin"
    assemble(binaries, ".global main\nmain: hlt", obj).check_returncode()
    result = subprocess.run([binaries / "cpul", rom, obj, obj], capture_output=True, text=True)
    assert result.returncode == 1
    assert "Multiple definition of symbol 'main'" in result.stderr
    assert not rom.exists()


def test_symbol_bindings(binaries: Path) -> None:
    """Check weak overrides and local visibility through the object API."""
    build = binaries.parent
    subprocess.run(["cmake", "--build", build, "--target", "test_symbol_bindings"], check=True)
    subprocess.run([build / "test_symbol_bindings"], check=True)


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


def test_initialized_data(binaries: Path, tmp_path: Path) -> None:
    """Reject initialized data in both ROM paths while retaining it in object output."""
    source = ".global main\nmain: hlt\n.data\n.word 0x1234"
    obj = tmp_path / "data.o"
    rom = tmp_path / "data.bin"
    flat = assemble(binaries, source, rom)
    assert flat.returncode != 0 and ".data" in flat.stderr
    assert not rom.exists()
    assemble(binaries, source, obj).check_returncode()
    link = subprocess.run([binaries / "cpul", rom, obj], capture_output=True, text=True)
    assert link.returncode != 0 and ".data" in link.stderr
    assert not rom.exists()


@pytest.mark.parametrize("first_size", [0, 49151])
def test_bss_limit(binaries: Path, tmp_path: Path, first_size: int) -> None:
    """Check exact fit and one byte past the address limit across object boundaries."""
    main = tmp_path / "main.o"
    data = tmp_path / "data.o"
    rom = tmp_path / "main.bin"
    source = f".global main\nmain: hlt\n.bss\n.res {first_size}"
    assemble(binaries, source, main).check_returncode()
    for extra in (0, 1):
        assemble(binaries, f".bss\n.res {49152 - first_size + extra}", data).check_returncode()
        result = subprocess.run(
            [binaries / "cpul", rom, main, data], capture_output=True, text=True
        )
        if extra:
            assert result.returncode != 0 and ".bss" in result.stderr
        else:
            result.check_returncode()


@pytest.mark.parametrize("section", [".text", ".rodata", ".data"])
def test_word_relocation_offset(binaries: Path, tmp_path: Path, section: str) -> None:
    """Check the offset of each symbolic word before narrowing it to 16 bits."""
    prefix = "A" * 65534
    source = f'.extern target\n{section}\n.ascii "{prefix}"\n'
    assemble(binaries, source + ".word target", tmp_path / "valid.o").check_returncode()
    obj = tmp_path / "overflow.o"
    result = assemble(binaries, source + ".word 0, target", obj)
    assert result.returncode == 1 and "relocation offset" in result.stderr
    assert not obj.exists()


@pytest.mark.parametrize("section", [".text", ".rodata"])
def test_relocation_input_bounds(binaries: Path, tmp_path: Path, section: str) -> None:
    """Prevent the last byte of an ABS16 patch from spilling into the next object."""
    left = tmp_path / "left.o"
    right = tmp_path / "right.o"
    rom = tmp_path / "image.bin"
    assemble(binaries, f".extern main\n{section}\n.word main", left).check_returncode()
    assemble(binaries, ".global main\nmain: hlt\n.rodata\n.byte 0xAB", right).check_returncode()
    data = bytearray(left.read_bytes())
    relocation = struct.Struct("<BHBHi")
    index, offset, kind, symbol, addend = relocation.unpack_from(data, -relocation.size)
    assert offset == 0
    relocation.pack_into(data, -relocation.size, index, 1, kind, symbol, addend)
    left.write_bytes(data)
    result = subprocess.run([binaries / "cpul", rom, left, right], capture_output=True, text=True)
    assert result.returncode == 1 and "section bounds" in result.stderr
    assert not rom.exists()


def test_flat_bss_limit(binaries: Path, tmp_path: Path) -> None:
    """Apply the RAM address limit to flat images without relocations."""
    source = "hlt\n.bss\n.res "
    assemble(binaries, source + "49152", tmp_path / "valid.bin").check_returncode()
    rom = tmp_path / "invalid.bin"
    result = assemble(binaries, source + "49153", rom)
    assert result.returncode == 1 and ".bss" in result.stderr
    assert not rom.exists()


@pytest.mark.parametrize("section", [".text", ".rodata"])
@pytest.mark.parametrize(("limit", "bss"), [(65536, 0), (16384, 1)])
def test_rom_layout(binaries: Path, tmp_path: Path, section: str, limit: int, bss: int) -> None:
    """Accept an exact fit but reject unaddressable bytes and overlapping RAM."""
    main = tmp_path / "main.o"
    tail = tmp_path / "tail.o"
    payload = "A" * (limit - 1)
    source = f'.global main\nmain: hlt\n{section}\n.ascii "{payload}"\n.bss\n.res {bss}'
    assemble(binaries, source, main).check_returncode()
    assemble(binaries, f"{section}\n.byte 1", tail).check_returncode()
    valid = tmp_path / "valid.bin"
    subprocess.run([binaries / "cpul", valid, main, "--rom-size", "0"], check=True)
    assert valid.stat().st_size == limit
    invalid = tmp_path / "invalid.bin"
    result = subprocess.run(
        [binaries / "cpul", invalid, main, tail, "--rom-size", "0"], capture_output=True, text=True
    )
    assert result.returncode == 1
    assert ("overlap" if bss else "16-bit") in result.stderr
    assert not invalid.exists()


def test_rom_padding_limit(binaries: Path, tmp_path: Path) -> None:
    """Reject configured ROM sizes beyond the CPU address space before padding."""
    obj = tmp_path / "main.o"
    rom = tmp_path / "oversized.bin"
    assemble(binaries, ".global main\nmain: hlt", obj).check_returncode()
    result = subprocess.run(
        [binaries / "cpul", rom, obj, "--rom-size", "65537"], capture_output=True, text=True
    )
    assert result.returncode == 1 and "16-bit" in result.stderr
    assert not rom.exists()


def test_rom_padding_overlaps_ram(binaries: Path, tmp_path: Path) -> None:
    """Include fill bytes when checking for ROM and BSS overlap."""
    obj = tmp_path / "main.o"
    rom = tmp_path / "image.bin"
    assemble(binaries, ".global main\nmain: hlt\n.bss\n.res 1", obj).check_returncode()
    result = subprocess.run(
        [binaries / "cpul", rom, obj, "--rom-size", "16385"], capture_output=True, text=True
    )
    assert result.returncode == 1 and "overlap" in result.stderr
    assert not rom.exists()


def test_entry_preserves_reset_stub(binaries: Path, tmp_path: Path) -> None:
    """Keep the reset jump first when the selected entry is in a later object."""
    help_text = subprocess.check_output([binaries / "cpul", "--help"], text=True)
    assert "--entry" in help_text and "0x0000" in help_text
    startup = tmp_path / "startup.o"
    program = tmp_path / "program.o"
    rom = tmp_path / "image.bin"
    assemble(binaries, ".extern start\njmp start", startup).check_returncode()
    assemble(binaries, ".global start\nstart: hlt", program).check_returncode()
    subprocess.run([binaries / "cpul", rom, startup, program, "--entry", "start"], check=True)
    assert rom.read_bytes()[:4] == bytes.fromhex("75 00 03 dd")


def test_multiplication_example(binaries: Path, tmp_path: Path) -> None:
    """Check stack initialization and carry propagation in the linked example."""
    example = TOOLCHAIN / "examples_asm" / "mul"
    main = tmp_path / "main.o"
    mul = tmp_path / "mul.o"
    rom = tmp_path / "mul.bin"
    assemble(binaries, (example / "main.s").read_text(), main).check_returncode()
    assemble(binaries, (example / "mul.s").read_text(), mul).check_returncode()
    subprocess.run([binaries / "cpul", rom, main, mul], check=True)
    image = rom.read_bytes()
    assert image.startswith(bytes.fromhex("14 ff fe"))
    assert bytes.fromhex("33 85 28 2d a8 27") in image


@pytest.mark.parametrize(
    "args",
    [
        ["one.s", "two.s", "out.bin"],
        ["one.s", "two.s", "-o", "out.bin"],
        ["one.s", "-o", "two.s", "-o", "out.bin"],
    ],
)
def test_extra_assembler_paths(binaries: Path, tmp_path: Path, args: list[str]) -> None:
    """Reject extra paths without overwriting a source or publishing an image."""
    (tmp_path / "one.s").write_text("nop")
    second = tmp_path / "two.s"
    second.write_text("hlt")
    result = subprocess.run([binaries / "cpua", "--no-preprocess", *args], cwd=tmp_path)
    assert result.returncode == 1
    assert second.read_text() == "hlt"
    assert not (tmp_path / "out.bin").exists()


def test_assembler_path_aliases(binaries: Path, tmp_path: Path) -> None:
    """Protect source files from direct, symbolic and hard-linked output paths."""
    source = tmp_path / "one.s"
    source.write_text("hlt")
    symlink = tmp_path / "alias.s"
    symlink.symlink_to(source)
    hardlink = tmp_path / "copy.o"
    hardlink.hardlink_to(source)
    for output in (source, symlink, hardlink):
        result = subprocess.run([binaries / "cpua", "--no-preprocess", source, "-o", output])
        assert result.returncode == 1
        assert source.read_text() == "hlt"


def test_linker_path_aliases(binaries: Path, tmp_path: Path) -> None:
    """Keep linker outputs distinct from all inputs and from each other."""
    main = tmp_path / "main.o"
    obj = tmp_path / "other.o"
    assemble(binaries, ".global main\nmain: hlt", main).check_returncode()
    assemble(binaries, "nop", obj).check_returncode()
    original = obj.read_bytes()
    rom = tmp_path / "out.bin"
    for output, map_path in ((rom, obj), (obj, rom), (rom, Path("out.bin"))):
        result = subprocess.run(
            [binaries / "cpul", output, main, obj, "--map", map_path], cwd=tmp_path
        )
        assert result.returncode == 1
        assert not rom.exists()
        assert obj.read_bytes() == original


def test_literal_preprocessor_path(
    binaries: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pass the exact source path to cpp even when it contains shell metacharacters."""
    monkeypatch.setenv("CASE", "")
    source = tmp_path / "file $CASE.S"
    source.write_text("#define STOP hlt\nSTOP\n")
    (tmp_path / "file .S").write_text("nop\n")
    rom = tmp_path / "literal.bin"
    subprocess.run([binaries / "cpua", source, rom], check=True)
    assert rom.read_bytes()[0] == 0xDD


def test_preprocessor_failure(binaries: Path, tmp_path: Path) -> None:
    """Stop assembly when cpp fails after producing partial output."""
    source = tmp_path / "broken.S"
    source.write_text("hlt\n#error broken\n")
    rom = tmp_path / "broken.bin"
    result = subprocess.run([binaries / "cpua", source, rom], capture_output=True, text=True)
    assert result.returncode == 1
    assert "Preprocessor failed" in result.stderr
    assert not rom.exists()


@pytest.mark.parametrize("has_previous_object", [False, True])
def test_failed_object_write(binaries: Path, tmp_path: Path, has_previous_object: bool) -> None:
    """Keep invalid symbols from replacing or creating object files."""
    obj = tmp_path / "program.o"
    if has_previous_object:
        assemble(binaries, ".global main\nmain: hlt", obj).check_returncode()
        previous = obj.read_bytes()
    result = assemble(binaries, "a" * 65536 + ":\nhlt", obj)
    assert result.returncode == 1
    assert "Symbol name too long" in result.stderr
    if has_previous_object:
        assert obj.read_bytes() == previous
    else:
        assert not obj.exists()
