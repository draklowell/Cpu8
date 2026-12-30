import pytest

from verification.computer import Computer
from verification.harness import RESULTS, STACK, dump_registers, execute
from verification.isa import Program


def write_smoke_program() -> Program:
    """Assemble a program that moves data, adds, uses the stack and jumps.

    Returns:
        The finished program.
    """
    program = Program()
    program.emit("ldi-sp-[word]", STACK)
    program.emit("ldi-x-[word]", 0x5A21)
    program.emit("ldi-y-[word]", 0x9966)
    program.emit("add-yl")
    program.emit("push-x")
    program.emit("pop-z")
    jump = program.emit("jmp-[word]")
    program.emit("hlt")
    program.patch(jump, program.address)
    dump_registers(program, RESULTS)
    program.emit("hlt")
    return program


@pytest.mark.bug("BUG-001", "BUG-002", "BUG-004", "BUG-005", "BUG-007")
@pytest.mark.bug("BUG-006", targets=("pcb",))
def test_unmodified_design_runs_a_program(unmodified_computer: Computer) -> None:
    """Run the design without any rework.

    Args:
        unmodified_computer: CPU without reworks.
    """
    execution = execute(unmodified_computer, write_smoke_program())
    observed, expected = execution.read_dump(RESULTS)
    assert execution.run.is_halted
    assert observed == expected


def test_design_with_documented_reworks_runs_a_program(computer: Computer) -> None:
    """Run the design after the blocking wiring bugs were reworked, ignoring the flags.

    Args:
        computer: Design under test.
    """
    execution = execute(computer, write_smoke_program())
    observed, expected = execution.read_dump(RESULTS)
    del observed["fr"], expected["fr"]
    assert execution.run.is_halted
    assert observed == expected
    assert not execution.run.contentions
