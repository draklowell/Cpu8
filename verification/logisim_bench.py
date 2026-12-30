import subprocess
import tempfile
import threading
from pathlib import Path
from types import TracebackType
from typing import Self

from decouple import config

from verification.netlists import ROOT

BENCH = Path(__file__).parent / "Bench.java"
MODEL = ROOT / "logisim" / "main.circ"
REPLY_TIMEOUT = 120


class LogisimCircuit:
    """One circuit of the Logisim model, simulated by Logisim-evolution itself.

    Args:
        name: Circuit name in the model.
        model: Logisim file.

    Attributes:
        inputs: Input pin widths in bits.
        outputs: Output pin widths in bits.
    """

    def __init__(self, name: str, model: Path = MODEL) -> None:
        jar = config("LOGISIM_JAR", default=str(ROOT / "build" / "logisim-evolution.jar"))
        self.errors = tempfile.TemporaryFile("w+")
        self.process = subprocess.Popen(
            ["java", "-Djava.awt.headless=true", "-cp", jar, str(BENCH), str(model), name],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self.errors,
            text=True,
        )
        assert self.process.stdin and self.process.stdout
        self.requests = self.process.stdin
        self.replies = self.process.stdout
        pins = [pin.split(":") for pin in self._read_line()]
        self.inputs = {label: int(width) for kind, label, width in pins if kind == "in"}
        self.outputs = {label: int(width) for kind, label, width in pins if kind == "out"}

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        """Stop the Logisim process."""
        self.process.kill()
        self.process.communicate()
        self.errors.close()

    def reset(self) -> None:
        """Discard all state, as if the circuit had been opened again."""
        self.requests.write("reset\n")

    def step(self, **levels: int) -> dict[str, str]:
        """Change input pins and propagate the circuit.

        Args:
            **levels: New input values. Omitted pins keep their value.

        Returns:
            Output pins as bit strings, most significant bit first. Undriven bits are "x" and
            conflicting bits are "E".
        """
        return self.step_many([levels])[0]

    def step_many(self, vectors: list[dict[str, int]]) -> list[dict[str, str]]:
        """Apply a sequence of input changes with one propagation after each.

        Args:
            vectors: Input changes in order.

        Returns:
            Output pins after every propagation.
        """
        replies = []
        for start in range(0, len(vectors), 100):
            batch = vectors[start : start + 100]
            for levels in batch:
                assignments = [f"{name}={int(value):x}" for name, value in levels.items()]
                self.requests.write(" ".join(["set", *assignments]) + "\n")
            self.requests.flush()
            replies += [self._read_reply() for _ in batch]
        return replies

    def _read_line(self) -> list[str]:
        watchdog = threading.Timer(REPLY_TIMEOUT, self.process.kill)
        watchdog.start()
        try:
            words = self.replies.readline().split()
        finally:
            watchdog.cancel()
        if not words:
            self.errors.seek(0)
            raise RuntimeError(f"Logisim stopped or did not answer: {self.errors.read()}")
        return words

    def _read_reply(self) -> dict[str, str]:
        reply = self._read_line()
        if reply == ["oscillating"]:
            raise RuntimeError("The circuit does not settle")
        return dict(output.split("=") for output in reply)
