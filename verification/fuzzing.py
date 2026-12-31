import random
from collections.abc import Callable
from dataclasses import dataclass, field

from verification.computer import Bus, Computer, Signals
from verification.isa import BYTE_REGISTERS, CONDITIONS, Reference, operand_size, read_opcodes

ADDRESS_SPACE = 65536
VECTOR_TABLE = 0x1C00
STACK_TOP = 0xFFFE
STACK_FLOOR = 0xFC00
STACK_LIMIT = 0x180
JUMP_SIZE = 3
EPILOGUE_SIZE = 40
CLOCKS_PER_INSTRUCTION = 13
HANDLER_CLOCKS = 200
CLOCKS_AFTER_HALT = 8
FETCH_CLOCKS = 2
ENTRY_CLOCKS = 3
REPORTED_INSTRUCTIONS = 5
CORNER_BYTES = (0x00, 0x01, 0x7F, 0x80, 0xFF)
STACK_POINTER_LOADS = ("ldi-sp-[word]", "mov-sp-z")
GROUPS: dict[str, tuple[str, ...]] = {
    "load": ("ldi-", "ld-", "ldx-"),
    "store": ("st-", "stx-"),
    "move": ("mov-",),
    "flag register": ("-fr",),
    "push": ("push-",),
    "pop": ("pop-",),
    "jump": ("j",),
    "call": ("cnz", "cz", "cnc", "cc", "cp", "cm-", "cmx", "call"),
    "return": ("rnz", "rz", "rnc", "rc", "rp", "rm", "ret"),
    "add": ("add", "adc", "inc", "icc"),
    "subtract": ("sub", "dec"),
    "borrow": ("sbb", "dcb"),
    "compare": ("cmp-", "cmpi"),
    "logic": ("nand", "xor", "nor", "not"),
    "other": ("shl", "shr", "nop", "inte", "intd"),
}


@dataclass(frozen=True)
class Event:
    """One transaction on the external bus.

    Attributes:
        kind: Either "read", "write" or "acknowledge".
        address: Address, or None when it is undefined or has no meaning.
        data: Written byte, or None when it is undefined or has no meaning.
        mask: Specified bits of the written byte.
    """

    kind: str
    address: int | None = None
    data: int | None = None
    mask: int = 0xFF

    def matches(self, observed: Event) -> bool:
        """Check an observed transaction against this expected one.

        Args:
            observed: Transaction of the design under test.

        Returns:
            True when the kind, the address and all specified data bits agree.
        """
        if (self.kind, self.address) != (observed.kind, observed.address):
            return False
        if self.data is None or observed.data is None:
            return self.data is observed.data
        return not (self.data ^ observed.data) & self.mask

    def __str__(self) -> str:
        address = "" if self.address is None else f" {self.address:04X}"
        data = "" if self.data is None else f" = {self.data:02X}"
        mask = "" if self.mask == 0xFF else f" (mask {self.mask:02X})"
        return f"{self.kind}{address}{data}{mask}"


class RecordedMemory(bytearray):
    """Memory that reports every single byte read.

    Attributes:
        record: Function that receives each address that is read.
    """

    record: Callable[[int], None] = staticmethod(lambda _: None)

    def __getitem__(self, address):
        if isinstance(address, int):
            self.record(address)
        return super().__getitem__(address)


class TracedReference(Reference):
    """Reference model that lists its bus transactions and supports interrupts.

    Attributes:
        events: Bus transactions in order.
        is_enabled: Whether interrupts are enabled.
        unknown_bits: Unspecified bits of stored flags by address.

    Args:
        memory: Initial memory.
    """

    def __init__(self, memory: bytes | bytearray) -> None:
        super().__init__(bytearray(memory))
        self.events: list[Event] = []
        self.is_enabled = True
        self.unknown_bits: dict[int, int] = {}
        self._record_memory(self.memory)

    def _record_memory(self, memory: bytes | bytearray) -> None:
        self.memory = RecordedMemory(memory)
        self.memory.record = lambda address: self.events.append(Event("read", address))

    def fork(self) -> TracedReference:
        """Copy the machine state for a trial step.

        Returns:
            Independent model without recorded transactions.
        """
        copy = object.__new__(TracedReference)
        copy.__dict__ = self.__dict__ | {
            "registers": dict(self.registers),
            "events": [],
            "unknown_bits": dict(self.unknown_bits),
            "writes": [],
            "trace": [],
        }
        copy._record_memory(self.memory)
        return copy

    def store(self, address: int, value: int, mask: int = 0xFF) -> None:
        """Write memory and record the transaction.

        Args:
            address: Address, wrapped to 16 bits.
            value: Byte to write.
            mask: Bits with a specified value.
        """
        super().store(address, value, mask)
        self.events.append(Event("write", address & 0xFFFF, value, mask))
        self.unknown_bits[address & 0xFFFF] = 0xFF & ~mask

    def step(self) -> None:
        """Execute one instruction and follow the interrupt enable state.

        A jump or call that is not taken skips its operand without reading it.
        """
        super().step()
        mnemonic = self.trace[-1][1]
        condition = CONDITIONS.get(mnemonic.removesuffix("-[word]")[1:])
        if operand_size(mnemonic) == 2 and condition and not condition(self.registers["fr"]):
            del self.events[-2:]
        if mnemonic in ("inte", "intd"):
            self.is_enabled = mnemonic == "inte"
        if mnemonic == "pop-fr":
            self.unknown_flags = self.unknown_bits.get(self.sp, 0)

    def enter_interrupt(self, code: int) -> None:
        """Push the program counter and jump through the vector table.

        Args:
            code: Byte that the interrupt controller drives during the acknowledge.
        """
        self.push_word(self.pc)
        self.events.append(Event("acknowledge"))
        vector = VECTOR_TABLE + code
        self.pc = self.memory[vector] << 8 | self.memory[vector + 1]


@dataclass
class FuzzProgram:
    """Random program that halts on a correct CPU.

    Attributes:
        seed: Seed that reproduces the program.
        length: Number of random instructions before the epilogue.
        memory: Initial memory.
        listing: Executed instructions with address and operand.
        interrupt_code: Byte that selects the interrupt vector.
        requests: Clock ranges with an active interrupt request.
    """

    seed: int
    length: int
    memory: bytes
    listing: list[tuple[int, str, int]] = field(default_factory=list)
    interrupt_code: int = 0
    requests: list[range] = field(default_factory=list)

    def is_requesting(self, clock: int) -> bool:
        """Check the interrupt request input.

        Args:
            clock: Clock after reset.

        Returns:
            True while a request is active.
        """
        return any(clock in request for request in self.requests)


@dataclass(frozen=True)
class Difference:
    """First difference between the design and the reference model.

    Attributes:
        description: Expected and observed behavior.
        instruction_count: Instructions that the reference model executed before it.
    """

    description: str
    instruction_count: int


class ProgramGenerator:
    """Writes a program while the reference model executes it.

    Every instruction is placed where the reference model fetches next. Jumps, calls and returns
    can therefore lead anywhere. An instruction is rejected when it depends on unspecified flags
    or continues at an address that the program has already used. The program never executes the
    same address twice, so it always reaches the epilogue.

    Args:
        seed: Seed of the program.
        length: Number of random instructions.
        has_interrupts: Whether to add an interrupt handler and requests.
    """

    def __init__(self, seed: int, length: int, has_interrupts: bool) -> None:
        self.random = random.Random(seed)
        self.has_interrupts = has_interrupts
        self.program = FuzzProgram(seed, length, b"")
        self.image = bytearray(self.random.randbytes(ADDRESS_SPACE))
        self.reference = TracedReference(self.image)
        self.used = bytearray(ADDRESS_SPACE)
        self.opcodes = read_opcodes()
        self.groups = [
            [name for name in self.opcodes if self._is_in_group(name, patterns)]
            for patterns in GROUPS.values()
        ]

    @staticmethod
    def _is_in_group(name: str, patterns: tuple[str, ...]) -> bool:
        return any(
            pattern in name if pattern.startswith("-") else name.startswith(pattern)
            for pattern in patterns
        )

    def generate(self) -> FuzzProgram:
        """Write the complete program.

        Returns:
            Program with a register dump and a halt at the end.
        """
        if self.has_interrupts:
            self._write_interrupt_handler()
            self._execute("ldi-sp-[word]", STACK_TOP)
        for _ in range(self.program.length):
            self._add_random_instruction()
        self._add_epilogue()
        self.program.memory = bytes(self.image)
        return self.program

    def _is_free(self, address: int, size: int) -> bool:
        return not any(self.used[(address + i) % ADDRESS_SPACE] for i in range(size))

    def _pick_free_address(self, size: int) -> int:
        while not self._is_free(address := self.random.randrange(ADDRESS_SPACE), size):
            pass
        return address

    def _place(self, address: int, code: bytes) -> None:
        for i, value in enumerate(code):
            location = (address + i) % ADDRESS_SPACE
            self.image[location] = value
            self.reference.memory[location] = value
            self.used[location] = 1

    def _encode(self, mnemonic: str, operand: int) -> bytes:
        return bytes([self.opcodes[mnemonic]]) + operand.to_bytes(operand_size(mnemonic))

    def _execute(self, mnemonic: str, operand: int = 0) -> None:
        address = self.reference.pc
        self._place(address, self._encode(mnemonic, operand))
        self.reference.events.clear()
        self.reference.step()
        self.program.listing.append((address, mnemonic, operand))
        for event in self.reference.events:
            if event.address is not None:
                self.used[event.address] = 1

    def _is_acceptable(self, mnemonic: str, operand: int) -> bool:
        trial = self.reference.fork()
        code = self._encode(mnemonic, operand)
        if not self._is_free(trial.pc, len(code)):
            return False
        locations = {(trial.pc + i) % ADDRESS_SPACE for i in range(len(code))}
        for i, value in enumerate(code):
            trial.memory[(trial.pc + i) % ADDRESS_SPACE] = value
        try:
            trial.step()
        except ValueError:
            return False
        accesses = [event for event in trial.events if event.address not in locations]
        if any(event.mask != 0xFF for event in accesses):
            return False
        if self.has_interrupts and not self._keeps_stack_private(mnemonic, trial, accesses):
            return False
        locations |= {event.address for event in accesses if event.address is not None}
        following = {(trial.pc + i) % ADDRESS_SPACE for i in range(JUMP_SIZE)}
        return self._is_free(trial.pc, JUMP_SIZE) and not following & locations

    def _keeps_stack_private(
        self, mnemonic: str, trial: TracedReference, accesses: list[Event]
    ) -> bool:
        if mnemonic in STACK_POINTER_LOADS:
            return False
        if not STACK_TOP - STACK_LIMIT <= trial.sp <= STACK_TOP:
            return False
        is_stack_instruction = trial.sp != self.reference.sp
        return is_stack_instruction or all(
            event.address is None or event.address < STACK_FLOOR for event in accesses
        )

    def _pick_operand(self, mnemonic: str) -> int:
        size = operand_size(mnemonic)
        if size == 1 and self.random.random() < 0.5:
            return self.random.choice(CORNER_BYTES)
        if size == 2 and not mnemonic.startswith(("ld", "st")):
            return self._pick_free_address(JUMP_SIZE)
        return self.random.randrange(256**size)

    def _add_random_instruction(self) -> None:
        for _ in range(100):
            mnemonic = self.random.choice(self.random.choice(self.groups))
            operand = self._pick_operand(mnemonic)
            if self._is_acceptable(mnemonic, operand):
                self._execute(mnemonic, operand)
                return
        self._execute("jmp-[word]", self._pick_free_address(JUMP_SIZE))

    def _add_epilogue(self) -> None:
        results = self._pick_free_address(EPILOGUE_SIZE)
        self.used[results : results + EPILOGUE_SIZE] = b"\1" * EPILOGUE_SIZE
        self._execute("jmp-[word]", self._pick_free_address(EPILOGUE_SIZE))
        for i, register in enumerate(BYTE_REGISTERS):
            self._execute(f"st-[word]-{register}", (results + i) % ADDRESS_SPACE)
        self._execute("mov-z-sp")
        for i, register in enumerate(("zl", "zh"), len(BYTE_REGISTERS)):
            self._execute(f"st-[word]-{register}", (results + i) % ADDRESS_SPACE)
        last = self.random.choice([self.opcodes["hlt"], *self._undefined_opcodes()])
        self.program.listing.append((self.reference.pc, f"halt with opcode {last:02X}", 0))
        self._place(self.reference.pc, bytes([last]))

    def _undefined_opcodes(self) -> list[int]:
        return sorted(set(range(256)) - set(self.opcodes.values()))

    def _write_interrupt_handler(self) -> None:
        self.used[STACK_FLOOR:] = b"\1" * (ADDRESS_SPACE - STACK_FLOOR)
        code = self.random.randrange(255)
        handler = self._pick_free_address(EPILOGUE_SIZE)
        self._place(VECTOR_TABLE + code, handler.to_bytes(2))
        body = [
            name
            for name, opcode in self.opcodes.items()
            if 0x85 <= opcode <= 0xDC and operand_size(name) == 0
            if name.split("-")[-1] == "ac" or not name.startswith(("inc", "dec", "icc", "dcb"))
            if not name.startswith("not") or name == "not-ac"
        ]
        plain = [name for name in body if not name.startswith(("adc", "sbb", "icc", "dcb"))]
        names = ["intd", "push-fr", "push-ac", *self.random.choices(plain, k=3)]
        names += ["pop-ac", "pop-fr", "inte", "ret"]
        self._place(handler, bytes(self.opcodes[name] for name in names))
        self.program.interrupt_code = code
        clock = 0
        timing = random.Random(self.program.seed)
        while clock < self.program.length * CLOCKS_PER_INSTRUCTION:
            clock += timing.randrange(20, 400)
            self.program.requests.append(range(clock, clock + timing.randrange(1, 60)))


def generate_program(seed: int, length: int, has_interrupts: bool = False) -> FuzzProgram:
    """Generate a random program that uses every defined instruction except inth.

    A program with fewer instructions has the same beginning when the seed is the same.

    Args:
        seed: Seed of the program.
        length: Number of random instructions.
        has_interrupts: Whether to interrupt the program at random clocks.

    Returns:
        The program.
    """
    return ProgramGenerator(seed, length, has_interrupts).generate()


def read_events(buses: list[Bus]) -> list[tuple[int, Event]]:
    """Convert sampled buses to transactions.

    Args:
        buses: Bus state of every clock.

    Returns:
        Clock and transaction in order.
    """
    events = []
    for clock, bus in enumerate(buses):
        if bus.is_reading:
            events.append((clock, Event("read", bus.address)))
        if bus.is_writing:
            events.append((clock, Event("write", bus.address, bus.data)))
        if bus.is_acknowledging:
            events.append((clock, Event("acknowledge")))
    return events


def check_program(computer: Computer, program: FuzzProgram) -> Difference | None:
    """Run a program on the design and compare every bus transaction with the reference model.

    The reference model follows the interrupts that the design accepts. Whether the design may
    or must accept a request is checked against the request input in the first fetch clock.

    Args:
        computer: Design under test.
        program: Program to run.

    Returns:
        The first difference, or None when the design is correct.
    """
    limit = CLOCKS_PER_INSTRUCTION * len(program.listing) + HANDLER_CLOCKS * len(program.requests)
    run = computer.run(
        program.memory,
        limit,
        schedule=lambda clock: Signals(is_interrupting=program.is_requesting(clock)),
        interrupt_code=program.interrupt_code,
    )
    observed = read_events(run.buses)
    reference = TracedReference(program.memory)
    position = 0
    previous = ""

    def describe(problem: str) -> Difference:
        description = f"{problem} at {reference.pc:04X} after {previous or 'reset'}"
        return Difference(description, len(reference.trace))

    while True:
        reference.events.clear()
        is_accepted = position + 2 < len(observed) and observed[position + 2][1].kind == (
            "acknowledge"
        )
        if position < len(observed):
            clock = observed[position][0] - (ENTRY_CLOCKS if is_accepted else FETCH_CLOCKS)
            levels = {program.is_requesting(clock), program.is_requesting(clock + 1)}
            is_possible = reference.is_enabled and previous != "interrupt entry"
            if is_accepted and not (is_possible and True in levels):
                return describe("unexpected interrupt")
            if not is_accepted and is_possible and levels == {True}:
                return describe("ignored interrupt")
        if is_accepted:
            reference.enter_interrupt(program.interrupt_code)
            previous = "interrupt entry"
        elif reference.memory[reference.pc] not in reference.mnemonics:
            break
        else:
            reference.events.clear()
            try:
                reference.step()
            except ValueError as error:
                return describe(str(error))
            previous = "{1} at {0:04X}".format(*reference.trace[-1])
        for expected in reference.events:
            if position == len(observed):
                return describe(f"{expected} is missing")
            if not expected.matches(observed[position][1]):
                return describe(f"expected {expected}, observed {observed[position][1]}")
            position += 1
        if reference.is_halted:
            break
    if not reference.is_halted:
        position += 1
    if position != len(observed) or not run.is_halted:
        return describe("the design does not halt")
    for _ in range(CLOCKS_AFTER_HALT):
        for clock_level in (True, False):
            bus = computer.apply(clock_level, Signals())
        if not bus.is_halted or bus.is_reading or bus.is_writing or bus.is_acknowledging:
            return describe("the design leaves the halt state")
    return None


def find_failing_instruction(
    computer: Computer, program: FuzzProgram, difference: Difference
) -> str:
    """Search for the shortest failing prefix of a failing program.

    The epilogue stores all registers, so the last random instruction of the shortest failing
    program is usually the first one with a wrong result.

    Args:
        computer: Design under test.
        program: Failing program.
        difference: First difference of this program.

    Returns:
        Report with the seed, the difference and the last executed instructions.
    """
    has_interrupts = bool(program.requests)
    passing, failing = -1, program.length
    middle = min(difference.instruction_count, program.length - 1)
    while failing - passing > 1:
        shorter = generate_program(program.seed, middle, has_interrupts)
        if shorter_difference := check_program(computer, shorter):
            program, difference, failing = shorter, shorter_difference, middle
        else:
            passing = middle
        middle = (passing + failing) // 2
    executed = program.listing[: failing + has_interrupts][-REPORTED_INSTRUCTIONS:]
    lines = [
        f"  {address:04X}  {mnemonic}" + (f" {operand:04X}" if operand_size(mnemonic) else "")
        for address, mnemonic, operand in executed
    ]
    header = f"seed {program.seed}, {failing} instructions: {difference.description}"
    return "\n".join([header, *lines])
