import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from dragonfly import ROOT, cli
from dragonfly.netlist import Terminal, inspect_module, list_modules
from simulator.export import MODULES
from simulator.simulator.engine.cadstar import parse_raw

BOARD = "alu_hub"
SIGNAL = "Net-(BC1-ALUZO)"
NETLIST = ROOT / "simulator" / MODULES[0][1]
FIXTURE = """
.HEA
.ADD_COM R1 "R" "resistor"
.ADD_COM C1 "C" "capacitor"
.ADD_COM TP1 "test point" "TestPoint:TestPoint_Pad_D1.0mm"
.ADD_COM U1 "unknown to simulator" ""
.ADD_COM J1 "isolated" ""
.ADD_TER R1 1 "VCC"
.TER C1 01
.ADD_TER R1 2 "/DATA 0"
.TER TP1 1
     U1 A10
.END
"""


def invoke(*args: str) -> int:
    """Run one inspection through the registered argument parser."""
    with patch.object(sys, "argv", ["dragonfly", "inspect", *args]):
        return cli.main()


def test_raw_records(tmp_path: Path) -> None:
    """Preserve passives, test points, original net boundaries and absent pin data."""
    path = tmp_path / "simulator" / MODULES[0][1]
    path.parent.mkdir(parents=True)
    path.write_text(FIXTURE)
    board = inspect_module(path.stem, tmp_path)
    assert board.component("J1").pins == []
    assert board.component("U1").footprint == ""
    assert board.component("TP1").value == "test point"
    assert board.pin("C1", "01").net == "VCC"
    assert board.pin("R1", "2").connections == [Terminal("TP1", "1"), Terminal("U1", "A10")]
    assert board.net("VCC") == [Terminal("R1", "1"), Terminal("C1", "01")]
    with pytest.raises(LookupError, match="pin"):
        board.pin("C1", "1")


@pytest.mark.parametrize(
    "data",
    [
        ".TER C1 1",
        '.ADD_TER C1 1 "gnd"',
        '.ADD_COM C1 "bad',
        FIXTURE + '.ADD_COM C1 "C" ""',
        FIXTURE + '.ADD_TER C1 2 "VCC"',
        FIXTURE + ".TER MISSING 1",
        ".ADD_COM U1 broken data",
    ],
)
def test_invalid_records(data: str) -> None:
    """Reject invalid records with a source line."""
    with pytest.raises(ValueError, match="Line"):
        parse_raw(data)


def test_repository_modules() -> None:
    """Check every exporter target against the original record counts."""
    modules = list_modules()
    assert [item.module for item in modules] == sorted(Path(path).stem for _, path in MODULES)
    for item in modules:
        data = (ROOT / item.source).read_text()
        raw = inspect_module(item.module).raw
        lines = [line.strip() for line in data.splitlines() if line.strip()]
        assert len(raw.components) == data.count(".ADD_COM")
        assert len(raw.nets) == data.count(".ADD_TER")
        assert sum(map(len, raw.nets.values())) == sum(
            line.startswith((".ADD_TER", ".TER")) or not line.startswith(".") for line in lines
        )


def test_source_connection() -> None:
    """Cross-check one multi-terminal connection against the original records."""
    lines = NETLIST.read_text().splitlines()
    start = next(i for i, line in enumerate(lines) if line.endswith(f'"{SIGNAL}"'))
    assert lines[start].split()[:3] == [".ADD_TER", "BC1", "A60"]
    assert lines[start + 1].split() == [".TER", "U10", "13"]
    assert lines[start + 2].split() == ["Zero1", "1"]
    module = inspect_module(BOARD)
    pin = module.pin("U10", "13")
    assert pin.net == SIGNAL
    assert pin.connections == [Terminal("BC1", "A60"), Terminal("Zero1", "1")]
    assert module.net(SIGNAL) == [
        Terminal("BC1", "A60"),
        Terminal("U10", "13"),
        Terminal("Zero1", "1"),
    ]
    assert module.component("C1").value == "C"
    assert module.pin("R1", "1").net != module.pin("R1", "2").net


@pytest.mark.parametrize(
    "args,field",
    [
        (["modules"], "modules"),
        (["module", BOARD], "components"),
        (["component", BOARD, "U10"], "pins"),
        (["pin", BOARD, "U10", "13"], "connections"),
        (["net", BOARD, SIGNAL], "terminals"),
    ],
)
def test_inspection(
    args: list[str], field: str, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Inspect from a subdirectory and verify deterministic read-only output."""
    monkeypatch.chdir(ROOT / "simulator")
    before = {path: path.stat().st_mtime_ns for path in NETLIST.parent.iterdir()}
    assert invoke(*args) == 0
    assert NETLIST.name in capsys.readouterr().out
    assert invoke(*args, "--json") == 0
    result = capsys.readouterr()
    assert not result.err
    assert "\x1b" not in result.out
    assert invoke(*args, "--json") == 0
    assert capsys.readouterr().out == result.out
    report = json.loads(result.out)
    assert report["schema_version"] == 1
    assert report["exit_code"] == 0
    assert report[field]
    if args[0] != "modules":
        assert report["source"] == NETLIST.relative_to(ROOT).as_posix()
    assert {path: path.stat().st_mtime_ns for path in NETLIST.parent.iterdir()} == before


@pytest.mark.parametrize(
    "args,reason",
    [
        (["module", "../alu_hub"], "module"),
        (["component", BOARD, "u10"], "component"),
        (["pin", BOARD, "U10", "013"], "pin"),
        (["pin", BOARD, "U10"], "pin"),
        (["net", BOARD, "NO_SUCH_NET"], "net"),
        (["signals"], "invalid choice"),
    ],
)
def test_invalid_query(args: list[str], reason: str, capsys: pytest.CaptureFixture[str]) -> None:
    """Report lookup errors and invalid input as structured argument failures."""
    assert invoke(*args, "--json") == 2
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["exit_code"] == 2
    assert reason in payload["error"].lower()
    assert payload["error"] in captured.err


def test_file_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Distinguish a missing export from malformed content without regenerating it."""
    path = tmp_path / "simulator" / MODULES[0][1]
    with patch(
        "dragonfly.inspection_cli.inspect_module",
        side_effect=lambda name: inspect_module(name, tmp_path),
    ):
        assert invoke("module", path.stem, "--json") == 3
        assert path.name in json.loads(capsys.readouterr().out)["error"]
        assert not path.parent.exists()
        path.parent.mkdir(parents=True)
        path.write_text("bad")
        assert invoke("module", path.stem, "--json") == 1
        assert path.name in json.loads(capsys.readouterr().out)["error"]
        assert path.read_text() == "bad"
