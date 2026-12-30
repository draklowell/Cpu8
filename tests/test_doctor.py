import json
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from dragonfly import cli
from dragonfly.doctor import (
    ROOT,
    Check,
    check_artifacts,
    check_tool,
    check_tools,
    doctor,
    exit_code,
)
from simulator.export import MODULES


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """Create a minimal checkout with complete inputs and no build outputs."""
    (tmp_path / "pyproject.toml").write_text('[project]\nrequires-python = ">=3.14,<3.15"\n')
    for directory in ["asm_toolchain", "emulator"]:
        (tmp_path / directory).mkdir()
        (tmp_path / directory / "CMakeLists.txt").write_text(
            "cmake_minimum_required(VERSION 3.20)\n"
        )
    paths = [tmp_path / "schematics/backplane/backplane.kicad_sch"]
    for source, output in MODULES:
        paths.append(tmp_path / "simulator" / source)
        netlist = tmp_path / "simulator" / output
        netlist.parent.mkdir(parents=True, exist_ok=True)
        netlist.write_text("data")
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
        path.with_suffix(".kicad_pcb").touch()
    return tmp_path


def test_fresh_checkout(checkout: Path) -> None:
    """Distinguish missing build products from missing prerequisites."""
    result = subprocess.CompletedProcess([], 0, "tool 3.30.1", "")
    with patch("shutil.which", return_value="tool"), patch("subprocess.run", return_value=result):
        checks = doctor(checkout)
    by_name = {check.name: check for check in checks}
    assert exit_code(checks) == 0
    assert by_name["Assembler"].status == "not_built"
    assert by_name["Emulator"].suggestion == "make emulator"
    assert by_name["Netlists"].status == "ok"
    assert by_name["Microcode tables"].suggestion == "make microcode"
    assert not (checkout / "build").exists()
    assert not (checkout / "microcode").exists()


def test_incomplete_checkout(checkout: Path) -> None:
    """Detect a missing declared source and a malformed EEPROM table."""
    with (checkout / "emulator/CMakeLists.txt").open("a") as file:
        file.write("add_executable(emulate\n  src/missing.cpp\n)\n")
    tables = checkout / "microcode/bin"
    tables.mkdir(parents=True)
    (tables / "table0.bin").write_bytes(b"bad")
    with patch("shutil.which", return_value=None):
        checks = check_tools(checkout) + check_artifacts(checkout)
    by_name = {check.name: check for check in checks}
    assert by_name["CMake sources"].detail == "emulator/src/missing.cpp"
    assert by_name["Microcode tables"].status == "incompatible"
    assert by_name["uv"].status == "missing"
    assert exit_code(checks) == 3
    assert exit_code([by_name["KiCad CLI"]]) == 0


def test_version_probe() -> None:
    """Reject an old tool and preserve a failed version probe."""
    with patch("shutil.which", return_value="tool"), patch("subprocess.run") as run:
        run.return_value = subprocess.CompletedProcess([], 0, "cmake version 3.19", "")
        outdated = check_tool("CMake", ["cmake", "--version"], ">=3.20")
        assert outdated.status == "incompatible"
        assert exit_code([outdated]) == 3
        run.side_effect = subprocess.TimeoutExpired("cmake", 5)
        failed = check_tool("CMake", ["cmake", "--version"])
        assert failed.status == "unknown"
        assert exit_code([failed]) == 1


@pytest.mark.parametrize("arguments", [["--help"], ["doctor", "--help"], ["--version"]])
def test_information(arguments: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    """Show help and version without invoking tool probes."""
    with patch.object(sys, "argv", ["dragonfly", *arguments]), patch.object(cli, "doctor") as probe:
        assert cli.main() == 0
        probe.assert_not_called()
    captured = capsys.readouterr()
    assert "dragonfly" in captured.out
    assert not captured.err


def test_report(capsys: pytest.CaptureFixture[str]) -> None:
    """Render the same checks for terminal and JSON output."""
    checks = [Check("CMake", "required", "missing", "cmake")]
    with patch.object(cli, "doctor", return_value=checks):
        with patch.object(sys, "argv", ["dragonfly", "doctor"]):
            assert cli.main() == 3
        assert "CMake" in capsys.readouterr().out
        with patch.object(sys, "argv", ["dragonfly", "doctor", "--json"]):
            assert cli.main() == 3
        captured = capsys.readouterr()
    assert not captured.err
    assert "\x1b" not in captured.out
    report = json.loads(captured.out)
    assert report["schema_version"] == 1
    assert report["exit_code"] == 3
    assert report["checks"][0]["status"] == "missing"


@pytest.mark.parametrize("argument, expected", [("--bad", 2), ("doctor", 1)])
def test_json_errors(argument: str, expected: int, capsys: pytest.CaptureFixture[str]) -> None:
    """Keep diagnostics separate from structured failures."""
    with patch.object(sys, "argv", ["dragonfly", argument, "--json"]):
        with patch.object(cli, "doctor", side_effect=OSError("cannot read project")):
            assert cli.main() == expected
    captured = capsys.readouterr()
    report = json.loads(captured.out)
    assert report["exit_code"] == expected
    assert report["error"] in captured.err


def test_subdirectory(checkout: Path) -> None:
    """Run the real entry point without tools and compare files before and after."""
    executable = shutil.which("dragonfly")
    assert executable
    for directory in ("dragonfly", "simulator"):
        (checkout / directory).mkdir(exist_ok=True)
    shutil.copytree(ROOT / "dragonfly", checkout / "dragonfly", dirs_exist_ok=True)
    shutil.copy(ROOT / "simulator/export.py", checkout / "simulator")

    def snapshot() -> dict[Path, bytes | None]:
        return {p: p.read_bytes() if p.is_file() else None for p in checkout.rglob("*")}

    before = snapshot()
    outputs = []
    for directory in (checkout, checkout / "emulator"):
        result = subprocess.run(
            [executable, "doctor", "--json"],
            cwd=directory,
            text=True,
            capture_output=True,
            env={"PATH": "", "PYTHONPATH": str(checkout), "PYTHONDONTWRITEBYTECODE": "1"},
        )
        assert result.returncode == 3
        assert result.stderr == ""
        outputs.append(json.loads(result.stdout))
    assert outputs[0] == outputs[1]
    assert snapshot() == before
