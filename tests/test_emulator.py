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
