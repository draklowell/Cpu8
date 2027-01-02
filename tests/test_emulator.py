import subprocess
from pathlib import Path

import pytest

from dragonfly import ROOT

MICROCODE_TABLE = ROOT / "microcode" / "bin" / "table.csv"


@pytest.fixture(scope="module")
def emulator_build(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build the emulator and its CPU regression executable in isolation."""
    build = tmp_path_factory.mktemp("emulator")
    subprocess.run(["make", "emulator", f"BUILD_DIR={build}"], cwd=ROOT, check=True)
    output = build / "emulator"
    subprocess.run(["cmake", "--build", output, "--target", "test_emulator"], check=True)
    return output


def test_cpu(emulator_build: Path) -> None:
    """Check ISA behavior and cycle ranges against the generated microcode table."""
    subprocess.run([emulator_build / "test_emulator", MICROCODE_TABLE], check=True)


def test_emulator_table() -> None:
    """Keep the bundled instruction metadata consistent with the microcode."""
    table = ROOT / "emulator" / "instructions" / "table.csv"
    assert table.read_text() == MICROCODE_TABLE.read_text()


@pytest.mark.parametrize("steps", ["x", "1x", "-2", "18446744073709551616"])
def test_invalid_step_count(emulator_build: Path, tmp_path: Path, steps: str) -> None:
    """Return a diagnostic for malformed or out-of-range step limits."""
    rom = tmp_path / "halt.bin"
    rom.write_bytes(b"\xdd")
    result = subprocess.run(
        [emulator_build / "emulate", MICROCODE_TABLE, rom, steps, "SILENT"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert result.stderr == f"Invalid step count: {steps}\n"


def test_invalid_verbosity(emulator_build: Path, tmp_path: Path) -> None:
    """Print option errors before trying to open program files."""
    result = subprocess.run(
        [emulator_build / "emulate", MICROCODE_TABLE, tmp_path / "missing.bin", "1", "UNKNOWN"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert result.stderr == "Unknown verbosity: UNKNOWN (use SILENT, STEP, or TRACE)\n"


@pytest.mark.parametrize("steps", ["0", "-1"])
def test_valid_step_count(emulator_build: Path, tmp_path: Path, steps: str) -> None:
    """Preserve zero-step inspection and run-until-halt."""
    rom = tmp_path / "halt.bin"
    rom.write_bytes(b"\xdd")
    result = subprocess.run(
        [emulator_build / "emulate", MICROCODE_TABLE, rom, steps, "SILENT"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert f"Cycles: {int(steps == '-1')}" in result.stdout.split("--- Execution Finished ---")[-1]


@pytest.mark.parametrize("size", [None, 65537])
def test_invalid_rom(emulator_build: Path, tmp_path: Path, size: int | None) -> None:
    """Reject a missing or oversized ROM before starting execution."""
    rom = tmp_path / "invalid.bin"
    if size is not None:
        rom.write_bytes(b"\xdd" * size)
    result = subprocess.run(
        [emulator_build / "emulate", MICROCODE_TABLE, rom, "1", "SILENT"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    message = "Unable to open program" if size is None else "Program too large for memory"
    assert result.stderr == f"Error: {message}: {rom}\n"
    assert "Starting Execution" not in result.stdout


@pytest.mark.parametrize("kind", ["missing", "short", "range", "duplicate", "incomplete"])
def test_invalid_table(emulator_build: Path, tmp_path: Path, kind: str) -> None:
    """Reject invalid instruction metadata before executing the ROM."""
    table = tmp_path / "invalid.csv"
    lines = MICROCODE_TABLE.read_text().splitlines()
    if kind != "missing":
        match kind:
            case "short":
                lines[1] = "00,000"
            case "range":
                lines[1] = "100,256,nop,3,3"
            case "duplicate":
                lines[-1] = lines[1]
            case "incomplete":
                lines.pop()
        table.write_text("\n".join(lines))
    rom = tmp_path / "halt.bin"
    rom.write_bytes(b"\xdd")
    result = subprocess.run(
        [emulator_build / "emulate", table, rom, "1", "SILENT"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1 and "instruction table" in result.stderr
    if kind == "short":
        assert result.stderr == f"Error: Invalid instruction table row 2 in {table}\n"
    assert "Starting Execution" not in result.stdout


def test_memory_dump_boundary(emulator_build: Path, tmp_path: Path) -> None:
    """Stop the memory display at the last address."""
    rom = tmp_path / "jump.bin"
    rom.write_bytes(b"\x75\xff\xff")
    result = subprocess.run(
        [emulator_build / "emulate", MICROCODE_TABLE, rom, "1", "SILENT"],
        capture_output=True,
        text=True,
        check=True,
    )
    final_dump = result.stdout.split("--- Execution Finished ---")[-1]
    assert "0xFFF0:" in final_dump
    assert "0x0000:" not in final_dump
