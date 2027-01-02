from dataclasses import dataclass
from pathlib import Path
from typing import Literal


@dataclass(frozen=True)
class Run:
    """Evidence from a bounded execution with a recorded input manifest.

    Attributes:
        backend: Implementation that produced the capture.
        rom: Flat program image.
        manifest: Input hashes, tool version, startup settings and stop reason.
        trace: Trace artifact for this run.
    """

    backend: Literal["emulator", "simulator"]
    rom: Path
    manifest: Path
    trace: Path


def run_program(
    rom: Path,
    *,
    backend: Literal["emulator", "simulator"],
    tables: Path,
    limit: int,
    output: Path,
) -> Run:
    """Execute a flat image with the selected existing backend and a finite budget.

    Args:
        rom: Linked binary image.
        backend: Implementation to invoke.
        tables: Emulator instruction CSV or simulator microcode directory.
        limit: Positive instruction count for the emulator or tick count for the simulator.
        output: New directory for observations and input provenance.

    Returns:
        Paths to the capture and the manifest describing this invocation.

    TODO:
        Adapt the emulator executable and SimulationEngine, bound runtime and record termination.
    """
    raise NotImplementedError("run_program")
