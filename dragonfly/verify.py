from pathlib import Path

from dragonfly.comparison import Difference
from dragonfly.execution import Run
from dragonfly.netlist import Module, Terminal


def verify_instruction(
    left: Run, right: Run, *, ordinal: int, fields: tuple[str, ...]
) -> Difference | None:
    """Compare two observations of a single completed instruction.

    Args:
        left: First run with input metadata.
        right: Second run with input metadata.
        ordinal: Zero-based dynamic instruction instance.
        fields: Architectural fields to check in priority order.

    Returns:
        The first disagreement at entry or completion, or None for matched observations.

    TODO:
        Check reset and ROM identity, align fetch bytes and compare the two post-states.
    """
    raise NotImplementedError("verify_instruction")


def verify_module(
    module: Module,
    left: Path,
    right: Path,
    *,
    inputs: tuple[Terminal, ...],
    outputs: tuple[Terminal, ...],
    edges: tuple[str, str],
) -> Difference | None:
    """Compare a board's recorded outputs under matching input vectors.

    Args:
        module: Board supplying exact terminal identifiers.
        left: First module capture with terminal mappings.
        right: Second module capture with terminal mappings.
        inputs: Explicit stimulus pins to match at each boundary.
        outputs: Explicit pins to compare after settling.
        edges: Corresponding clock edge selectors for the two captures.

    Returns:
        The first output difference with sample positions, or None for aligned agreement.

    TODO:
        Bind probes to terminals, reject unequal stimuli and establish a sampling window.
    """
    raise NotImplementedError("verify_module")


def verify_program(left: Run, right: Run, *, fields: tuple[str, ...]) -> Difference | None:
    """Compare program behavior from aligned startup through termination.

    Args:
        left: First bounded run.
        right: Second bounded run.
        fields: Required architectural registers, flags and observable effects.

    Returns:
        The first state or termination difference, or None for complete matched runs.

    TODO:
        Check input provenance, align instruction boundaries and verify halt or limit evidence.
    """
    raise NotImplementedError("verify_program")
