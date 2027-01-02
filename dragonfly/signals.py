from pathlib import Path
from typing import Literal

from dragonfly.netlist import Module, Terminal
from simulator.simulator.base import WaveformChunk


def trace_physical(
    modules: tuple[Module, ...], module: str, terminal: Terminal, *, backplane: Path | None = None
) -> dict[str, list[Terminal]]:
    """Follow documented conductor connections from a board terminal.

    Args:
        modules: Raw boards with source paths.
        module: Starting board stem.
        terminal: Local reference and pin.
        backplane: Explicit connector wiring evidence for inter-board joins.

    Returns:
        Reachable terminals grouped by module with the original pin names.

    TODO:
        Use Module.net and validate connector mappings before crossing board boundaries.
    """
    raise NotImplementedError("trace_physical")


def trace_logical(
    module: Module,
    terminal: Terminal,
    *,
    direction: Literal["drivers", "loads"],
    context: WaveformChunk,
) -> list[Terminal]:
    """Identify model-dependent logical neighbors at one simulator tick.

    Args:
        module: Physical board and source for the terminal.
        terminal: Local starting pin.
        direction: Requested upstream or downstream dependency.
        context: Recorded input levels and model variables for the selected tick.

    Returns:
        Qualified local endpoints supported by the active IC model and enables.

    TODO:
        Map raw pins to models and require known select, enable and clock conditions.
    """
    raise NotImplementedError("trace_logical")


def observe_signal(
    chunks: tuple[WaveformChunk, ...], network: str, *, start: int, stop: int
) -> tuple[WaveformChunk, ...]:
    """Select observed network transitions from a simulation capture.

    Args:
        chunks: Original immutable tick records in time order.
        network: Exact runtime network name including its simulator prefix.
        start: First included tick.
        stop: Exclusive end tick.

    Returns:
        Initial observation and changes in state or drivers with original tick evidence.

    TODO:
        Resolve the network and preserve floating, conflicting and unavailable observations.
    """
    raise NotImplementedError("observe_signal")
