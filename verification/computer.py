from abc import ABC, abstractmethod
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from simulator.engine.entities.base import Component

from verification.circuit import Circuit
from verification.logisim_bench import LogisimCircuit
from verification.netlists import ROOT, read_boards
from verification.repairs import REPAIRS, apply_repairs

MICROCODE = ROOT / "microcode" / "bin"
RESET_CLOCKS = 2
ACCESS_TICKS = 10


@dataclass
class Signals:
    """External inputs of the CPU during one clock.

    Attributes:
        is_reset: Whether reset is asserted.
        is_waiting: Whether the wait request is asserted.
        is_interrupting: Whether an interrupt is requested.
    """

    is_reset: bool = False
    is_waiting: bool = False
    is_interrupting: bool = False


@dataclass
class Bus:
    """External bus sampled when the CPU has settled in the second half of a clock.

    Attributes:
        address: Address, or None when it is undriven or conflicting.
        data: Byte driven by the CPU, or None when any bit is undriven.
        is_reading: Whether the CPU reads memory.
        is_writing: Whether the CPU writes memory.
        is_halted: Whether the CPU signals a halt.
        is_acknowledging: Whether the CPU acknowledges an interrupt.
    """

    address: int | None
    data: int | None
    is_reading: bool
    is_writing: bool
    is_halted: bool
    is_acknowledging: bool


@dataclass
class Run:
    """Observable result of a program.

    Attributes:
        memory: Final memory.
        writes: Memory writes in order. None marks an undefined address or byte.
        reads: Addresses of memory reads in order.
        buses: Bus state of every clock.
        is_halted: Whether the CPU halted before the clock limit.
        contentions: Driving pins of nodes with several drivers, by net name.
    """

    memory: bytearray
    writes: list[tuple[int | None, int | None]] = field(default_factory=list)
    reads: list[int | None] = field(default_factory=list)
    buses: list[Bus] = field(default_factory=list)
    is_halted: bool = False
    contentions: dict[str, list[str]] = field(default_factory=dict)


class ExternalMemory(Component):
    """Asynchronous memory and interrupt controller on the external connector.

    Attributes:
        data: Memory contents, or None while no program is loaded.
        interrupt_code: Byte driven during an interrupt acknowledge.
    """

    ADDRESS_PINS = tuple(f"A{i}" for i in range(16))
    DATA_PINS = tuple(f"D{i}" for i in range(8))

    data: bytearray | None = None
    interrupt_code: int = 0

    def _init(self) -> None:
        self.history: deque[int] = deque(maxlen=ACCESS_TICKS)

    def propagate(self) -> None:
        """Drive the data bus with the byte that was selected one access time earlier."""
        if self.data is None or any(self.is_floating(pin) for pin in ("READ", "ACKNOWLEDGE")):
            return
        if not self.get("READ"):
            address = sum(self.get(pin) << i for i, pin in enumerate(self.ADDRESS_PINS))
            value = self.data[address]
        elif not self.get("ACKNOWLEDGE"):
            value = self.interrupt_code
        else:
            self.history.clear()
            return
        self.history.append(value)
        if len(self.history) == ACCESS_TICKS:
            for i, pin in enumerate(self.DATA_PINS):
                self.set(pin, bool(self.history[0] >> i & 1))


class Computer(ABC):
    """CPU connected to 64 KiB of memory and driven clock by clock."""

    @abstractmethod
    def apply(self, clock: bool, signals: Signals) -> Bus:
        """Drive the CPU inputs and wait until the CPU and the memory settle.

        Args:
            clock: Clock level. Registers load on the rising edge.
            signals: External control inputs.

        Returns:
            The settled bus.
        """

    @abstractmethod
    def restart(self, memory: bytearray, interrupt_code: int) -> None:
        """Return to the state directly after power-on.

        Args:
            memory: Memory to connect. Reads always see its current contents.
            interrupt_code: Byte that the interrupt controller drives during an acknowledge.
        """

    def contentions(self) -> dict[str, list[str]]:
        """Find nodes with several active drivers.

        Returns:
            Driving pins by net name. Logisim reports conflicts as undefined levels instead.
        """
        return {}

    def close(self) -> None:
        """Release external resources."""

    def run(
        self,
        memory: bytes,
        limit: int = 4000,
        schedule: Callable[[int], Signals] = lambda _: Signals(),
        interrupt_code: int = 0,
    ) -> Run:
        """Restart, reset and run the CPU until it halts.

        A write is stored once per clock, after the bus has settled and before the next rising
        edge.

        Args:
            memory: Initial memory of up to 64 KiB starting at address 0.
            limit: Largest number of clocks after reset.
            schedule: External inputs for each clock after reset.
            interrupt_code: Byte that the interrupt controller drives during an acknowledge.

        Returns:
            The observed bus traffic and final state.
        """
        run = Run(bytearray(memory).ljust(65536, b"\0"))
        self.restart(run.memory, interrupt_code)
        for _ in range(RESET_CLOCKS):
            self.apply(False, Signals(is_reset=True))
            self.apply(True, Signals(is_reset=True))
        self.apply(False, Signals(is_reset=True))
        self.apply(False, Signals())
        for clock in range(limit):
            signals = schedule(clock)
            self.apply(True, signals)
            run.contentions |= self.contentions()
            bus = self.apply(False, signals)
            run.contentions |= self.contentions()
            run.buses.append(bus)
            if bus.is_reading:
                run.reads.append(bus.address)
            if bus.is_writing:
                run.writes.append((bus.address, bus.data))
                if bus.address is not None and bus.data is not None:
                    run.memory[bus.address] = bus.data
            if bus.is_halted:
                run.is_halted = True
                break
        return run


class KicadComputer(Computer):
    """CPU made of all KiCad boards on the backplane.

    Args:
        target: Either "schematic" or "pcb".
        exports: Directory with schematic exports.
        is_repaired: Whether to apply the documented reworks.
        floating_level: Level that inputs read from undriven nodes.
        rom_directory: Directory with the eight microcode images.
    """

    ADDRESS = tuple(f"PAD2.{pin}" for pin in range(22, 38))
    DATA = tuple(f"PAD2.{pin}" for pin in range(4, 12))
    NOT_CLOCK = "PAD2.2"
    NOT_WRITE = "PAD2.12"
    NOT_READ = "PAD2.13"
    NOT_HALT = "PAD2.14"
    NOT_WAIT = "PAD2.15"
    INTERRUPT = "PAD2.16"
    NOT_ACKNOWLEDGE = "PAD2.17"
    RESET = "PAD2.18"

    def __init__(
        self,
        target: str,
        exports: Path,
        is_repaired: bool = True,
        floating_level: bool = False,
        rom_directory: Path = MICROCODE,
    ) -> None:
        boards = read_boards(target, exports)
        self.boards = apply_repairs(boards, REPAIRS[target]) if is_repaired else boards
        self.floating_level = floating_level
        self.roms = {
            f"TABLE{i + 1}": (rom_directory / f"table{i}.bin").read_bytes() for i in range(8)
        }
        self.restart(bytearray(65536), 0)

    def restart(self, memory: bytearray, interrupt_code: int) -> None:
        """Rebuild the circuit with all registers cleared.

        Args:
            memory: Memory to connect.
            interrupt_code: Byte that the interrupt controller drives during an acknowledge.
        """
        self.circuit = Circuit(self.boards, self.roms, self.floating_level)
        external = ExternalMemory("external", {})
        external.data = memory
        external.interrupt_code = interrupt_code
        self.circuit.attach(
            external,
            dict(zip(external.ADDRESS_PINS, self.ADDRESS))
            | dict(zip(external.DATA_PINS, self.DATA))
            | {"READ": self.NOT_READ, "ACKNOWLEDGE": self.NOT_ACKNOWLEDGE},
        )

    def contentions(self) -> dict[str, list[str]]:
        """Find nodes with several active drivers.

        Returns:
            Driving pins by net name.
        """
        return self.circuit.contentions()

    def apply(self, clock: bool, signals: Signals) -> Bus:
        """Drive the external connector and wait until the boards settle.

        Args:
            clock: Clock level.
            signals: External control inputs.

        Returns:
            The settled bus.
        """
        circuit = self.circuit
        circuit.drive(self.NOT_CLOCK, not clock)
        circuit.drive(self.RESET, signals.is_reset)
        circuit.drive(self.NOT_WAIT, not signals.is_waiting)
        circuit.drive(self.INTERRUPT, signals.is_interrupting)
        circuit.settle()
        return Bus(
            address=self.read_word(self.ADDRESS),
            data=self.read_word(self.DATA),
            is_reading=circuit.read(self.NOT_READ) is False,
            is_writing=circuit.read(self.NOT_WRITE) is False,
            is_halted=circuit.read(self.NOT_HALT) is False,
            is_acknowledging=circuit.read(self.NOT_ACKNOWLEDGE) is False,
        )

    def read_word(self, pads: tuple[str, ...]) -> int | None:
        """Combine header pins into a number.

        Args:
            pads: Pins from the least significant bit.

        Returns:
            The value, or None when a pin is undriven.
        """
        levels = [self.circuit.read(pad) for pad in pads]
        if None in levels:
            return None
        return sum(bool(level) << i for i, level in enumerate(levels))


class LogisimComputer(Computer):
    """CPU circuit of the Logisim model."""

    def __init__(self) -> None:
        self.circuit = LogisimCircuit("CPU")
        self.memory = bytearray(65536)
        self.interrupt_code = 0

    def restart(self, memory: bytearray, interrupt_code: int) -> None:
        """Discard all simulation state.

        Args:
            memory: Memory to connect.
            interrupt_code: Byte that the interrupt controller drives during an acknowledge.
        """
        self.memory = memory
        self.interrupt_code = interrupt_code
        self.circuit.reset()

    def close(self) -> None:
        """Stop the Logisim process."""
        self.circuit.close()

    def apply(self, clock: bool, signals: Signals) -> Bus:
        """Drive the pins of the CPU circuit, then answer a new read.

        The data input keeps its value during the clock edge, as memory with a hold time does.

        Args:
            clock: Clock level.
            signals: External control inputs.

        Returns:
            The settled bus.
        """
        outputs = self.circuit.step(
            Clk=clock,
            NotReset=not signals.is_reset,
            NotWait=not signals.is_waiting,
            Irq=signals.is_interrupting,
        )
        address = parse_bits(outputs["Address"])
        if outputs["MR"] == "1" and address is not None:
            outputs = self.circuit.step(DataIn=self.memory[address])
        elif outputs["IntAck"] == "1":
            outputs = self.circuit.step(DataIn=self.interrupt_code)
        return Bus(
            address=address,
            data=parse_bits(outputs["DataOut"]),
            is_reading=outputs["MR"] == "1",
            is_writing=outputs["MW"] == "1",
            is_halted=outputs["NotHalt"] == "0",
            is_acknowledging=outputs["IntAck"] == "1",
        )


def parse_bits(bits: str) -> int | None:
    """Convert a Logisim value to a number.

    Args:
        bits: Bit string.

    Returns:
        The value, or None when a bit is undriven or conflicting.
    """
    return int(bits, 2) if set(bits) <= {"0", "1"} else None
