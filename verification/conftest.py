from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

import pytest
from simulator.engine.cadstar import RawNetlist

from verification.computer import Computer, KicadComputer, LogisimComputer
from verification.netlists import ROOT, read_boards

TARGETS = {
    "logisim": "Logisim model",
    "schematic": "KiCad schematics",
    "pcb": "KiCad PCB layouts",
}
REGISTRY = ROOT / "docs" / "bugs" / "README.md"
REGISTRY_COLUMNS = {"logisim": "Logisim", "schematic": "Schematics", "pcb": "PCB"}


def pytest_addoption(parser: pytest.Parser) -> None:
    """Register the options that select the design under test.

    Args:
        parser: Pytest option parser.
    """
    group = parser.getgroup("verification")
    group.addoption("--target", choices=TARGETS, default="schematic", help="design to verify")
    group.addoption(
        "--netlists",
        type=Path,
        default=ROOT / "build" / "netlists",
        help="directory with fresh schematic exports",
    )
    group.addoption("--summary", type=Path, help="Markdown file that receives the report")


def pytest_configure(config: pytest.Config) -> None:
    """Register the markers that link tests to bug reports and restrict them to one design.

    Args:
        config: Pytest configuration.
    """
    config.addinivalue_line(
        "markers",
        "bug(*identifiers, targets): the test fails while one of these CPU bugs is present, "
        "by default in every design that the bug registry lists as affected",
    )
    config.addinivalue_line("markers", "target(name): the test applies only to this design")


def read_open_bugs(target: str) -> set[str]:
    """List the bugs that the registry reports for a design or for the microcode it runs.

    Args:
        target: Design under test.

    Returns:
        Bug identifiers.
    """
    lines = REGISTRY.read_text().splitlines()
    rows = [[cell.strip() for cell in line.split("|")[1:-1]] for line in lines if "| " in line]
    header = next(row for row in rows if "Bug" in row)
    columns = [header.index(REGISTRY_COLUMNS[target]), header.index("Microcode")]
    return {
        row[0][1:8]
        for row in rows
        if row[0].startswith("[BUG-") and "Affected" in {row[column] for column in columns}
    }


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Drop tests of other designs and attach bug identifiers to the reports.

    Args:
        config: Pytest configuration.
        items: Collected tests, changed in place.
    """
    target = config.getoption("--target")
    open_bugs = read_open_bugs(target)
    other = "kicad" if target == "logisim" else "logisim"
    items[:] = [
        item
        for item in items
        if item.path.parent.name != other
        and all(marker.args == (target,) for marker in item.iter_markers("target"))
    ]
    for item in items:
        for marker in item.iter_markers("bug"):
            if target in marker.kwargs.get("targets", TARGETS):
                item.user_properties += [
                    ("bug", identifier) for identifier in marker.args if identifier in open_bugs
                ]


@pytest.fixture(scope="session")
def target(request: pytest.FixtureRequest) -> str:
    """Name the design under test.

    Args:
        request: Pytest request.

    Returns:
        Either "logisim", "schematic" or "pcb".
    """
    return request.config.getoption("--target")


@pytest.fixture(scope="session")
def netlists(request: pytest.FixtureRequest) -> Path:
    """Locate the fresh schematic exports.

    Args:
        request: Pytest request.

    Returns:
        Directory with one CADSTAR file per board.
    """
    return request.config.getoption("--netlists")


@pytest.fixture(scope="session")
def boards(target: str, netlists: Path) -> dict[str, RawNetlist]:
    """Read the unmodified boards of the KiCad target.

    Args:
        target: Design under test.
        netlists: Directory with schematic exports.

    Returns:
        Raw netlists keyed by the module prefix.
    """
    return read_boards(target, netlists)


@pytest.fixture(scope="session")
def computer(target: str, netlists: Path) -> Iterator[Computer]:
    """Build the complete CPU, with the documented reworks on KiCad targets.

    Without the reworks a single wiring bug stops the CPU and hides all other faults. The
    unmodified boards are covered by unmodified_computer and by the board tests.

    Args:
        target: Design under test.
        netlists: Directory with schematic exports.

    Yields:
        The CPU connected to memory.
    """
    cpu = LogisimComputer() if target == "logisim" else KicadComputer(target, netlists)
    yield cpu
    cpu.close()


@pytest.fixture(scope="session")
def unmodified_computer(target: str, netlists: Path, computer: Computer) -> Computer:
    """Build the complete CPU exactly as designed.

    Args:
        target: Design under test.
        netlists: Directory with schematic exports.
        computer: Reworked CPU, which equals the design for Logisim.

    Returns:
        The CPU connected to memory.
    """
    return computer if target == "logisim" else KicadComputer(target, netlists, is_repaired=False)


def pytest_terminal_summary(
    terminalreporter: pytest.TerminalReporter, config: pytest.Config
) -> None:
    """Report the result per bug and list failures that no known bug explains.

    Args:
        terminalreporter: Pytest reporter with all results.
        config: Pytest configuration.
    """
    failures = terminalreporter.stats.get("failed", []) + terminalreporter.stats.get("error", [])
    passes = [r for r in terminalreporter.stats.get("passed", []) if r.when == "call"]
    outcomes: dict[str, list[bool]] = defaultdict(list)
    unexplained = []
    for report in passes + failures:
        bugs = [value for name, value in report.user_properties if name == "bug"]
        for bug in bugs:
            outcomes[bug].append(report.passed)
        if report.failed and not bugs:
            unexplained.append(report)

    lines = [
        f"## {TARGETS[config.getoption('--target')]}",
        "",
        f"{len(passes)} passed, {len(failures)} failed.",
        "",
        "| Known bug | Failing tests | Passing tests |",
        "| --- | ---: | ---: |",
        *(
            f"| {bug} | {results.count(False)} | {results.count(True)} |"
            for bug, results in sorted(outcomes.items())
            if False in results
        ),
        "",
    ]
    if unexplained:
        lines += ["Failures without a known bug:", ""]
        lines += [f"- `{report.nodeid}`" for report in unexplained]
        lines.append("")
    text = "\n".join(lines)
    terminalreporter.write_line("")
    terminalreporter.write_line(text)
    if path := config.getoption("--summary"):
        with path.open("a") as summary:
            summary.write(text + "\n")
