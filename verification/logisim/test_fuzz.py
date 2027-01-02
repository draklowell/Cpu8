import pytest

from verification.computer import Computer
from verification.fuzzing import check_program, find_failing_instruction, generate_program
from verification.isa import read_opcodes


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    """Create one test per random program.

    Args:
        metafunc: Collected test function.
    """
    if "seed" in metafunc.fixturenames:
        first = metafunc.config.getoption("--fuzz-seed")
        count = metafunc.config.getoption("--fuzz-programs")
        metafunc.parametrize("seed", range(first, first + count))


@pytest.mark.bug("BUG-010", "BUG-011", "BUG-015", "BUG-018")
@pytest.mark.parametrize(
    "has_interrupts",
    [False, pytest.param(True, marks=pytest.mark.bug("BUG-012"))],
    ids=["program", "interrupts"],
)
def test_random_program_matches_the_reference_model(
    computer: Computer, request: pytest.FixtureRequest, seed: int, has_interrupts: bool
) -> None:
    """Compare every bus transaction of a random program with the reference model.

    Args:
        computer: Design under test.
        request: Pytest request with the program length.
        seed: Seed of the program.
        has_interrupts: Whether to interrupt the program at random clocks.
    """
    length = request.config.getoption("--fuzz-length")
    program = generate_program(seed, length, has_interrupts)
    difference = check_program(computer, program)
    assert difference is None, find_failing_instruction(computer, program, difference)


def test_random_programs_use_every_instruction() -> None:
    """Check that the generator reaches every defined instruction except inth."""
    names = {name for seed in range(20) for _, name, _ in generate_program(seed, 200).listing}
    assert set(read_opcodes()) - names == {"hlt", "inth"}


@pytest.mark.parametrize("has_interrupts", [False, True])
def test_shorter_program_is_a_prefix(has_interrupts: bool) -> None:
    """Check the property that find_failing_instruction depends on.

    Args:
        has_interrupts: Whether to interrupt the program at random clocks.
    """
    short, long = (generate_program(7, length, has_interrupts).listing for length in (30, 90))
    assert short[:30] == long[:30]
