import json
from pathlib import Path

import pytest

BOARDS = [
    "alu_hub",
    "backplane",
    "core_1",
    "core_2",
    "core_3",
    "interface",
    "program_counter",
    "register_file_accum",
    "stack_pointer",
]
MISSING_POWER_FLAG = "power_pin_not_driven"


@pytest.fixture(scope="session")
def rules(netlists: Path) -> Path:
    """Locate the KiCad rule check reports next to the netlist exports.

    Args:
        netlists: Directory with schematic exports.

    Returns:
        Directory with the JSON reports.
    """
    return netlists.parent / "rules"


def list_violations(violations: list[dict]) -> list[str]:
    """Describe KiCad violations on one line each.

    Args:
        violations: Records with a type, a description and the affected items.

    Returns:
        Sorted descriptions.
    """
    return sorted(
        " | ".join(
            [
                f"{violation['type']}: {violation['description']}",
                *(item["description"] for item in violation["items"]),
            ]
        )
        for violation in violations
    )


@pytest.mark.target("schematic")
@pytest.mark.parametrize(
    "board",
    [
        pytest.param(board, marks=pytest.mark.bug("BUG-007")) if board == "core_1" else board
        for board in BOARDS
    ],
)
def test_schematic_has_no_electrical_rule_errors(board: str, rules: Path) -> None:
    """Check the electrical rules, except for missing power flags on supply connectors.

    Args:
        board: Report name.
        rules: Directory with the reports.
    """
    report = json.loads((rules / f"{board}-erc.json").read_text())
    errors = [
        violation
        for sheet in report["sheets"]
        for violation in sheet["violations"]
        if violation["severity"] == "error" and violation["type"] != MISSING_POWER_FLAG
    ]
    assert list_violations(errors) == []


@pytest.mark.target("pcb")
@pytest.mark.parametrize("board", BOARDS)
def test_layout_has_no_copper_errors(board: str, rules: Path) -> None:
    """Check clearances and look for unrouted connections in the copper.

    Args:
        board: Report name.
        rules: Directory with the reports.
    """
    report = json.loads((rules / f"{board}-drc.json").read_text())
    errors = [violation for violation in report["violations"] if violation["severity"] == "error"]
    assert list_violations(errors + report["unconnected_items"]) == []


@pytest.mark.target("pcb")
@pytest.mark.parametrize(
    "board",
    [
        pytest.param("alu_hub", marks=pytest.mark.bug("BUG-003")),
        "backplane",
        pytest.param("core_1", marks=pytest.mark.bug("BUG-006")),
        pytest.param("core_2", marks=pytest.mark.bug("BUG-002", "BUG-005")),
        pytest.param("core_3", marks=pytest.mark.bug("BUG-002")),
        pytest.param("interface", marks=pytest.mark.bug("BUG-004")),
        "program_counter",
        "register_file_accum",
        "stack_pointer",
    ],
)
def test_layout_matches_the_schematic(board: str, rules: Path) -> None:
    """Compare parts and pad nets with the schematic, as KiCad does before fabrication.

    Args:
        board: Report name.
        rules: Directory with the reports.
    """
    report = json.loads((rules / f"{board}-drc.json").read_text())
    assert list_violations(report["schematic_parity"]) == []
