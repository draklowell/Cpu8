from pathlib import Path

from dragonfly import ROOT
from dragonfly.comparison import Difference, Finding


def export_netlist(module: str, output: Path, *, root: Path = ROOT) -> Path:
    """Export one configured schematic to an explicit new CADSTAR file.

    Args:
        module: Export target from simulator.export.MODULES.
        output: Destination netlist.
        root: Project checkout.

    Returns:
        The completed export path.

    TODO:
        Resolve the schematic, call the existing exporter in isolation and check the file.
    """
    raise NotImplementedError("export_netlist")


def validate_netlist(source: Path) -> list[Finding]:
    """Check the structure and terminal assignments of a single raw export.

    Args:
        source: CADSTAR file to read.

    Returns:
        Findings in source order, including conflicting terminal assignments.

    TODO:
        Reuse parse_raw and define diagnostics for invalid records and repeated pins.
    """
    raise NotImplementedError("validate_netlist")


def compare_netlists(left: Path, right: Path) -> list[Difference]:
    """Compare two physical exports of the same module.

    Args:
        left: First CADSTAR file.
        right: Second CADSTAR file.

    Returns:
        Ordered part and connectivity changes with both source paths.

    TODO:
        Match exact references and pins, then compare metadata and net membership.
    """
    raise NotImplementedError("compare_netlists")
