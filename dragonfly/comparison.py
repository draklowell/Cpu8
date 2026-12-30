from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Finding:
    """A validation issue tied to a record or an artifact.

    Attributes:
        source: Input file containing the issue.
        location: Record line, part, net or ROM address.
        code: Stable rule identifier.
        detail: Human-readable evidence for this finding.
    """

    source: Path
    location: str
    code: str
    detail: str


@dataclass(frozen=True)
class Difference:
    """A pair of observations at corresponding source positions.

    Attributes:
        left_source: First artifact.
        right_source: Second artifact.
        field: Exact qualified identifier or architectural field.
        left: Recorded first value, with None for an absent record.
        right: Recorded second value, with None for an absent record.
        left_index: Native ordinal or timestamp on the first side, if applicable.
        right_index: Native ordinal or timestamp on the second side, if applicable.
    """

    left_source: Path
    right_source: Path
    field: str
    left: int | str | None
    right: int | str | None
    left_index: int | None = None
    right_index: int | None = None
