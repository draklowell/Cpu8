from dataclasses import dataclass

from verification.computer import Computer, Run
from verification.isa import BYTE_REGISTERS, Program, Reference

CLOCKS_PER_INSTRUCTION = 16
DUMP_SIZE = len(BYTE_REGISTERS)
DUMP_ORDER = ("fr", "ac", "xh", "yl", "yh", "zl", "zh")
RESULTS = 0x4000
STACK = 0xFF00


@dataclass
class Execution:
    """A program executed by the design under test and by the reference model.

    Attributes:
        run: Observed bus traffic and memory.
        reference: Reference model after the same program.
    """

    run: Run
    reference: Reference

    def read_dump(self, address: int) -> tuple[dict[str, int], dict[str, int]]:
        """Read registers that dump_registers stored.

        Args:
            address: First address of the dump.

        Returns:
            Observed and expected registers by name.
        """
        observed = self.run.memory[address : address + DUMP_SIZE]
        expected = self.reference.memory[address : address + DUMP_SIZE]
        return dict(zip(DUMP_ORDER, observed)), dict(zip(DUMP_ORDER, expected))


def dump_registers(program: Program, address: int) -> None:
    """Store all byte registers, flags first, without changing any of them.

    Args:
        program: Program to extend.
        address: First of DUMP_SIZE result bytes.
    """
    for i, register in enumerate(DUMP_ORDER):
        program.emit(f"st-[word]-{register}", address + i)


def load_registers(program: Program, **values: int) -> None:
    """Load byte registers with immediate values.

    Args:
        program: Program to extend.
        **values: Values by register name.
    """
    for register, value in values.items():
        program.emit(f"ldi-{register}-[byte]", value)


def execute(computer: Computer, program: Program, interrupt_code: int = 0) -> Execution:
    """Run a finished program on the design and on the reference model.

    The clock limit follows from the number of reference instructions, so a design that goes
    astray stops soon.

    Args:
        computer: Design under test.
        program: Program that ends with hlt.
        interrupt_code: Byte that the interrupt controller drives during an acknowledge.

    Returns:
        Both results.
    """
    reference = Reference(program.memory)
    reference.run()
    limit = (len(reference.trace) + 4) * CLOCKS_PER_INSTRUCTION
    return Execution(
        computer.run(bytes(program.memory), limit, interrupt_code=interrupt_code), reference
    )
