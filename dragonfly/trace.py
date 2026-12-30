from dataclasses import dataclass
from pathlib import Path

from dragonfly.comparison import Difference


@dataclass(frozen=True)
class Sample:
    """One observation with its native coordinate and explicitly recorded fields.

    Attributes:
        source: Originating trace or capture.
        index: Instruction ordinal or integer capture time.
        unit: Instruction, simulator tick or declared waveform timescale.
        values: Available scalar fields with unknown states preserved as strings.
    """

    source: Path
    index: int
    unit: str
    values: dict[str, int | str]


def inspect_trace(source: Path, *, start: int, count: int) -> list[Sample]:
    """Read a bounded window of instruction records.

    Args:
        source: Emulator TRACE log or simulator instruction capture.
        start: First zero-based instruction ordinal.
        count: Maximum number of records.

    Returns:
        Observations in execution order with source positions.

    TODO:
        Match the producer format and separate fetch addresses from post-step register values.
    """
    raise NotImplementedError("inspect_trace")


def compare_traces(left: Path, right: Path, *, fields: tuple[str, ...]) -> Difference | None:
    """Compare recorded instruction boundaries in ordinal order.

    Args:
        left: First instruction capture.
        right: Second instruction capture.
        fields: Ordered fields required on both sides.

    Returns:
        First differing field or unmatched record, or None for complete agreement.

    TODO:
        Check boundary conventions, normalize observed fields and detect early termination.
    """
    raise NotImplementedError("compare_traces")


def inspect_waveform(
    source: Path, *, signals: tuple[str, ...], start: int, stop: int
) -> list[Sample]:
    """Read selected VCD signals over a half-open time interval.

    Args:
        source: Simulator or hardware VCD file.
        signals: Fully scoped signal names.
        start: Inclusive start in source units.
        stop: Exclusive end in source units.

    Returns:
        Entry values and transitions with exact capture times and four-state values.

    TODO:
        Read the VCD timescale, resolve aliases and retain simultaneous changes.
    """
    raise NotImplementedError("inspect_waveform")


def compare_waveforms(
    left: Path,
    right: Path,
    *,
    signals: dict[str, str],
    anchors: tuple[int, int],
    duration_ps: int,
) -> Difference | None:
    """Compare aligned observations over a bounded physical time interval.

    Args:
        left: First waveform path.
        right: Second waveform path.
        signals: Explicit left to right channel names.
        anchors: Corresponding event times in each file's native units.
        duration_ps: Common comparison interval in picoseconds.

    Returns:
        First differing signal and native times or None for full agreement.

    TODO:
        Validate widths and coverage, reconcile timescales and align events to the anchors.
    """
    raise NotImplementedError("compare_waveforms")
