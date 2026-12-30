from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from itertools import product
from random import Random

import pytest

from verification.logisim_bench import LogisimCircuit

BYTES = range(256)
EDGE_BYTES = (0x00, 0x01, 0x0F, 0x10, 0x7F, 0x80, 0xF0, 0xFF)
RANDOM = Random(8)
OPERANDS = [
    *product(EDGE_BYTES, EDGE_BYTES),
    *((a, RANDOM.randrange(256)) for a in BYTES for _ in range(16)),
]
FLOATING = "x" * 8
ARITHMETIC: dict[str, tuple[int, int, Callable[[int, int], int]]] = {
    "add": (0x9, 0, lambda a, b: a + b),
    "add with carry": (0x9, 1, lambda a, b: a + b + 1),
    "subtract with borrow": (0x6, 0, lambda a, b: a + 0xFF - b),
    "subtract": (0x6, 1, lambda a, b: a + 0x100 - b),
    "pass": (0x0, 0, lambda a, _: a),
    "increment": (0x0, 1, lambda a, _: a + 1),
    "decrement": (0xF, 0, lambda a, _: a + 0xFF),
    "decrement with carry": (0xF, 1, lambda a, _: a + 0x100),
}
LOGIC: dict[str, tuple[int, Callable[[int, int], int]]] = {
    "nand": (0x4, lambda a, b: 0xFF - (a & b)),
    "xor": (0x6, lambda a, b: a ^ b),
    "nor": (0x1, lambda a, b: 0xFF - (a | b)),
    "not": (0x0, lambda a, _: 0xFF - a),
}


@dataclass(frozen=True)
class Storage:
    """One byte of state in a subcircuit.

    Attributes:
        circuit: Name of the subcircuit.
        load: Input levels that select the byte as the load target.
        select: Input levels that put the byte on the output pin.
        output: Output pin.
        bits: Position of the byte in the output pin.
        values: Bytes that the register must store.
    """

    circuit: str
    load: dict[str, int]
    select: dict[str, int] = field(default_factory=dict)
    output: str = "DOut"
    bits: slice = slice(None)
    values: range = BYTES


STORAGES = {
    "AC": Storage("Accumulator", {"FromD": 1}, {"ToD": 1}),
    "ARGH": Storage("ArgumentRegister", {"HFromD": 1}, {"HToD": 1}),
    "ARGL": Storage("ArgumentRegister", {"LFromD": 1}, {"LToD": 1}),
    "FR": Storage("FlagRegister", {"FromD": 1}, {"ToD": 1}, values=range(0, 256, 32)),
    "IR": Storage("InstructionRegister", {"FromD": 1}, output="Instruction"),
    "XH": Storage("RegisterFile", {"FromD": 0x09}, {"ToD": 0x09}),
    "YL": Storage("RegisterFile", {"FromD": 0x0A}, {"ToD": 0x0A}),
    "YH": Storage("RegisterFile", {"FromD": 0x0B}, {"ToD": 0x0B}),
    "ZL": Storage("RegisterFile", {"FromD": 0x0C}, {"ToD": 0x0C}),
    "ZH": Storage("RegisterFile", {"FromD": 0x0D}, {"ToD": 0x0D}),
    "PCH": Storage("ProgramCounter", {"HFromD": 1}, {"HToD": 1}),
    "PCL": Storage("ProgramCounter", {"LFromD": 1}, {"LToD": 1}),
    "SPH": Storage("StackPointer", {"HFromD": 1}, {"HToD": 1}),
    "SPL": Storage("StackPointer", {"LFromD": 1}, {"LToD": 1}),
    "AH": Storage("AddressRegister", {"HFromD": 1}, output="Address", bits=slice(0, 8)),
    "AL": Storage("AddressRegister", {"LFromD": 1}, output="Address", bits=slice(8, 16)),
}
COUNTERS = {
    "ProgramCounter": ("PCH", "PCL"),
    "StackPointer": ("SPH", "SPL"),
    "AddressRegister": ("AH", "AL"),
}


@pytest.fixture(scope="module")
def running_circuits() -> Iterator[dict[str, LogisimCircuit]]:
    """Keep one Logisim process per subcircuit until the end of the module.

    Yields:
        Running subcircuits by name, filled by the circuit fixture.
    """
    benches: dict[str, LogisimCircuit] = {}
    yield benches
    for bench in benches.values():
        bench.close()


@pytest.fixture
def circuit(
    running_circuits: dict[str, LogisimCircuit], request: pytest.FixtureRequest
) -> LogisimCircuit:
    """Discard the state of a subcircuit and release all controls.

    Args:
        running_circuits: Processes that earlier tests started.
        request: Pytest request with the circuit name.

    Returns:
        The subcircuit out of reset, with the clock low and nothing selected.
    """
    name = request.param
    if name not in running_circuits:
        running_circuits[name] = LogisimCircuit(name)
    bench = running_circuits[name]
    bench.reset()
    bench.step(**{pin: int(pin.startswith("Not")) for pin in bench.inputs})
    return bench


def each_storage(*names: str, bugs: dict[str, str] | None = None) -> pytest.MarkDecorator:
    """Parametrize a test over registers together with their subcircuits.

    Args:
        *names: Registers, or nothing for all of them.
        bugs: Known bugs by register.

    Returns:
        Parametrize decorator for the arguments circuit and storage.
    """
    cases = [
        pytest.param(
            STORAGES[name].circuit,
            STORAGES[name],
            id=name,
            marks=[pytest.mark.bug(bugs[name])] if bugs and name in bugs else [],
        )
        for name in names or STORAGES
    ]
    return pytest.mark.parametrize(("circuit", "storage"), cases, indirect=["circuit"])


each_counter = pytest.mark.parametrize(
    ("circuit", "halves"), COUNTERS.items(), ids=list(COUNTERS), indirect=["circuit"]
)


def place_on_bus(bench: LogisimCircuit, value: int) -> dict[str, int]:
    """Choose the input levels for a byte on the data bus.

    The flag register joins the ALU flags with bits 5 to 7 of the bus and expects that the ALU
    releases them during a bus load. The bench cannot release an input pin, so the pin repeats
    the bus. The instruction tests cover the released pin in the complete CPU.

    Args:
        bench: Circuit under test.
        value: Byte on the bus.

    Returns:
        Levels of the data input and of the ALU flags, if the circuit has them.
    """
    flags = {"FlagsIn": value >> 5} if "FlagsIn" in bench.inputs else {}
    return {"DIn": value, **flags}


def clock(bench: LogisimCircuit, **levels: int) -> None:
    """Apply control levels for one rising clock edge and release them while the clock is low.

    Args:
        bench: Circuit with the clock low.
        **levels: Levels during the edge.
    """
    released = {name: int(name.startswith("Not")) for name in levels if name != "DIn"}
    bench.step_many([levels, {"Clk": 1}, {"Clk": 0}, released])


def load(bench: LogisimCircuit, storage: Storage, value: int) -> None:
    """Load a register at a rising clock edge.

    Args:
        bench: Circuit with the clock low.
        storage: Register to load.
        value: Byte on the data input.
    """
    clock(bench, **place_on_bus(bench, value), **storage.load)


def read(bench: LogisimCircuit, storage: Storage) -> str:
    """Select a register for one propagation.

    Args:
        bench: Circuit under test.
        storage: Register to read.

    Returns:
        Its eight output bits.
    """
    level = bench.step(**storage.select)[storage.output][storage.bits]
    bench.step(**dict.fromkeys(storage.select, 0))
    return level


def read_word(bench: LogisimCircuit, halves: tuple[str, str]) -> int:
    """Read both bytes of a counter.

    Args:
        bench: Circuit under test.
        halves: Names of the high and the low byte.

    Returns:
        The 16-bit count.
    """
    return int("".join(read(bench, STORAGES[half]) for half in halves), 2)


def load_word(bench: LogisimCircuit, halves: tuple[str, str], value: int) -> None:
    """Load both bytes of a counter.

    Args:
        bench: Circuit under test.
        halves: Names of the high and the low byte.
        value: The 16-bit count.
    """
    for half, byte in zip(halves, value.to_bytes(2)):
        load(bench, STORAGES[half], byte)


def compute(
    bench: LogisimCircuit, operands: list[tuple[int, int]], **controls: int
) -> list[dict[str, str]]:
    """Apply one ALU operation to many operands.

    Args:
        bench: ALU circuit.
        operands: Pairs of A and B.
        **controls: Select, mode and carry levels.

    Returns:
        ALU outputs for each pair.
    """
    bench.step(Enable=1, **controls)
    return bench.step_many([{"AIn": a, "BIn": b} for a, b in operands])


@pytest.mark.parametrize("circuit", ["ALU"], indirect=True)
@pytest.mark.parametrize("operation", ARITHMETIC)
def test_alu_arithmetic(circuit: LogisimCircuit, operation: str) -> None:
    """Compare result, sign, inverted carry and zero with integer arithmetic.

    Args:
        circuit: ALU circuit.
        operation: Name of the operation.
    """
    select, carry, function = ARITHMETIC[operation]
    outputs = compute(circuit, OPERANDS, Sel=select, Mode=0, Carry=1 - carry)
    totals = [function(a, b) for a, b in OPERANDS]
    expected = [
        (f"{total & 0xFF:08b}", f"{total & 0xFF == 0:b}{total < 0x100:b}{total >> 7 & 1}")
        for total in totals
    ]
    assert [(output["DOut"], output["FlagsOut"]) for output in outputs] == expected


@pytest.mark.parametrize("circuit", ["ALU"], indirect=True)
@pytest.mark.parametrize("operation", LOGIC)
def test_alu_logic(circuit: LogisimCircuit, operation: str) -> None:
    """Compare result, sign and zero with bitwise logic. The carry is not specified.

    Args:
        circuit: ALU circuit.
        operation: Name of the operation.
    """
    select, function = LOGIC[operation]
    outputs = compute(circuit, OPERANDS, Sel=select, Mode=1, Carry=1)
    results = [function(a, b) for a, b in OPERANDS]
    assert [output["DOut"] for output in outputs] == [f"{result:08b}" for result in results]
    assert [output["FlagsOut"][::2] for output in outputs] == [
        f"{result == 0:b}{result >> 7}" for result in results
    ]


@pytest.mark.parametrize("circuit", ["ALU"], indirect=True)
def test_alu_zero_and_sign_for_every_result(circuit: LogisimCircuit) -> None:
    """Produce each of the 256 results once.

    Args:
        circuit: ALU circuit.
    """
    outputs = compute(circuit, [(a, 0) for a in BYTES], Sel=0x9, Mode=0, Carry=1)
    assert [output["DOut"] for output in outputs] == [f"{a:08b}" for a in BYTES]
    assert [a for a in BYTES if outputs[a]["FlagsOut"][0] == "1"] == [0]
    assert [a for a in BYTES if outputs[a]["FlagsOut"][2] == "1"] == list(range(128, 256))


@pytest.mark.parametrize("circuit", ["ALU"], indirect=True)
def test_alu_floats_when_not_selected(circuit: LogisimCircuit) -> None:
    """Release the bus and the flags without the enable signal.

    Args:
        circuit: ALU circuit.
    """
    circuit.step(Enable=1, AIn=0x5A, BIn=0xC3)
    assert circuit.step(Enable=0) == {"DOut": FLOATING, "FlagsOut": "xxx"}


@each_storage()
def test_register_loads_every_value(circuit: LogisimCircuit, storage: Storage) -> None:
    """Load at the rising edge and keep the byte while the bus changes.

    Args:
        circuit: Circuit with nothing selected.
        storage: Register under test.
    """
    stored = []
    for value in storage.values:
        load(circuit, storage, value)
        circuit.step(**place_on_bus(circuit, value ^ 0xFF))
        stored.append(read(circuit, storage))
    assert stored == [f"{value:08b}" for value in storage.values]


@each_storage()
def test_register_holds_without_a_load(circuit: LogisimCircuit, storage: Storage) -> None:
    """Ignore clock edges without a load, and bus changes after the edge of a load.

    Args:
        circuit: Circuit with nothing selected.
        storage: Register under test.
    """
    load(circuit, storage, 0xA0)
    clock(circuit, **place_on_bus(circuit, 0x40))
    assert read(circuit, storage) == "10100000"
    circuit.step(**place_on_bus(circuit, 0x60), **storage.load)
    circuit.step_many([{"Clk": 1}, place_on_bus(circuit, 0x80), {"Clk": 0}])
    assert read(circuit, storage) == "01100000"


@each_storage(bugs={"ARGH": "BUG-006", "ARGL": "BUG-006"})
def test_register_ignores_a_strobe_after_the_edge(
    circuit: LogisimCircuit, storage: Storage
) -> None:
    """Load only at the next edge when the strobe arrives while the clock is high.

    The step counter advances at the rising edge, so every strobe of the CPU arrives like this,
    together with a bus value of the previous step.

    Args:
        circuit: Circuit with nothing selected.
        storage: Register under test.
    """
    load(circuit, storage, 0xA0)
    circuit.step_many([place_on_bus(circuit, 0x40), {"Clk": 1}, storage.load])
    early = read(circuit, storage)
    circuit.step_many([{"Clk": 0}, place_on_bus(circuit, 0xC0), {"Clk": 1}])
    assert read(circuit, storage) == "11000000"
    assert early == "10100000"


@each_storage()
def test_register_reset_is_asynchronous(circuit: LogisimCircuit, storage: Storage) -> None:
    """Clear the register without a clock edge.

    Args:
        circuit: Circuit with nothing selected.
        storage: Register under test.
    """
    load(circuit, storage, 0xE0)
    assert read(circuit, storage) == "11100000"
    circuit.step_many([{"NotReset": 0}, {"NotReset": 1}])
    assert read(circuit, storage) == "00000000"


@each_storage(*(name for name, storage in STORAGES.items() if storage.select))
def test_register_floats_when_not_selected(circuit: LogisimCircuit, storage: Storage) -> None:
    """Release the bus after a load, during a load and during a clock edge.

    Args:
        circuit: Circuit with nothing selected.
        storage: Register under test.
    """
    outputs = circuit.step_many([storage.load, {"Clk": 1}, {"Clk": 0}])
    assert {output["DOut"] for output in outputs} == {FLOATING}


@pytest.mark.parametrize(
    ("circuit", "names"),
    [
        ("ArgumentRegister", ("ARGH", "ARGL")),
        ("RegisterFile", ("XH", "YL", "YH", "ZL", "ZH")),
        *COUNTERS.items(),
    ],
    ids=["ArgumentRegister", "RegisterFile", *COUNTERS],
    indirect=["circuit"],
)
def test_registers_of_one_circuit_are_independent(
    circuit: LogisimCircuit, names: tuple[str, ...]
) -> None:
    """Rewrite each register in turn and compare all of them.

    Args:
        circuit: Circuit with nothing selected.
        names: Registers of the circuit.
    """
    storages = [STORAGES[name] for name in names]
    contents = [0x11 * (i + 1) for i in range(len(storages))]
    for storage, value in zip(storages, contents):
        load(circuit, storage, value)
    for i, storage in enumerate(storages):
        contents[i] ^= 0xFF
        load(circuit, storage, contents[i])
        assert [int(read(circuit, item), 2) for item in storages] == contents


@pytest.mark.parametrize("circuit", ["RegisterFile"], indirect=True)
def test_register_file_ignores_other_bus_codes(circuit: LogisimCircuit) -> None:
    """Neither load nor drive for the bus codes of other components.

    Args:
        circuit: Register file.
    """
    storages = [item for item in STORAGES.values() if item.circuit == "RegisterFile"]
    foreign = [code for code in range(32) if code not in range(0x09, 0x0E)]
    for storage in storages:
        load(circuit, storage, 0xA5)
    for code in foreign:
        clock(circuit, DIn=0x3C, FromD=code)
    outputs = circuit.step_many([{"ToD": code} for code in foreign])
    assert {output["DOut"] for output in outputs} == {FLOATING}
    assert {read(circuit, storage) for storage in storages} == {"10100101"}


@pytest.mark.parametrize("circuit", ["Accumulator"], indirect=True)
@pytest.mark.parametrize(
    ("shift", "function"),
    [("ShiftLeft", lambda value: value << 1 & 0xFF), ("ShiftRight", lambda value: value >> 1)],
    ids=["left", "right"],
)
def test_accumulator_shift(
    circuit: LogisimCircuit, shift: str, function: Callable[[int], int]
) -> None:
    """Shift every value on its way to the bus and leave the register unchanged.

    Args:
        circuit: Accumulator.
        shift: Shift control pin.
        function: Expected result.
    """
    for value in BYTES:
        load(circuit, STORAGES["AC"], value)
        assert circuit.step(**{shift: 1})["DOut"] == FLOATING
        assert circuit.step(ToD=1)["DOut"] == f"{function(value):08b}"
        assert circuit.step(**{shift: 0})["DOut"] == f"{value:08b}"
        circuit.step(ToD=0)


@pytest.mark.parametrize("circuit", ["ArgumentRegister"], indirect=True)
def test_argument_register_always_feeds_the_alu(circuit: LogisimCircuit) -> None:
    """Drive both ALU operands while the bus outputs float.

    Args:
        circuit: Argument register.
    """
    load(circuit, STORAGES["ARGH"], 0x5A)
    load(circuit, STORAGES["ARGL"], 0xC3)
    assert circuit.step() == {"DOut": FLOATING, "HOut": "01011010", "LOut": "11000011"}


@pytest.mark.parametrize("circuit", ["FlagRegister"], indirect=True)
def test_flag_register_updates_from_the_alu(circuit: LogisimCircuit) -> None:
    """Store the ALU flags in bits 5 to 7 and clear the other bits.

    Args:
        circuit: Flag register.
    """
    for flags in range(8):
        clock(circuit, DIn=0xFF, FlagsIn=flags, Update=1)
        outputs = circuit.step(ToD=1, FlagsIn=7 - flags)
        assert outputs == {"DOut": f"{flags << 5:08b}", "FlagsOut": f"{flags:03b}"}
        circuit.step(ToD=0)


@pytest.mark.bug("BUG-015")
@pytest.mark.parametrize("circuit", ["FlagRegister"], indirect=True)
def test_flag_register_stores_low_bits_from_the_bus(circuit: LogisimCircuit) -> None:
    """Keep all eight bits of a bus load, as the boards do.

    Args:
        circuit: Flag register.
    """
    stored = []
    for value in BYTES:
        load(circuit, STORAGES["FR"], value)
        stored.append(read(circuit, STORAGES["FR"]))
    assert stored == [f"{value:08b}" for value in BYTES]


@pytest.mark.parametrize(
    ("circuit", "control"),
    [
        ("ProgramCounter", "NotInc"),
        ("StackPointer", "NotInc"),
        ("StackPointer", "NotDec"),
        ("AddressRegister", "NotInc"),
        ("AddressRegister", "NotDec"),
    ],
    indirect=["circuit"],
)
def test_counter_crosses_borders(
    circuit: LogisimCircuit, request: pytest.FixtureRequest, control: str
) -> None:
    """Count over nibble and byte borders and wrap around at the ends.

    Args:
        circuit: Counter circuit.
        request: Pytest request.
        control: Active low count control.
    """
    halves = COUNTERS[request.node.callspec.params["circuit"]]
    delta = 1 if control == "NotInc" else -1
    for border in (0x0000, 0x0010, 0x0100, 0x1000, 0x1300, 0x8000):
        start = (border - 3 * delta) & 0xFFFF
        load_word(circuit, halves, start)
        observed = [read_word(circuit, halves)]
        for _ in range(6):
            clock(circuit, **{control: 0})
            observed.append(read_word(circuit, halves))
        assert observed == [(start + delta * i) & 0xFFFF for i in range(7)]


@each_counter
def test_counter_counts_only_at_the_rising_edge(
    circuit: LogisimCircuit, halves: tuple[str, str]
) -> None:
    """Hold without a count control, and when the control is active only while the clock is high.

    Args:
        circuit: Counter circuit.
        halves: Names of the high and the low byte.
    """
    load_word(circuit, halves, 0x12FF)
    clock(circuit)
    for control in circuit.inputs.keys() & {"NotInc", "NotDec"}:
        circuit.step_many([{"Clk": 1}, {control: 0}, {"Clk": 0}, {control: 1}])
    assert read_word(circuit, halves) == 0x12FF


@pytest.mark.parametrize("circuit", ["StepCounter"], indirect=True)
def test_step_counter_counts_and_wraps(circuit: LogisimCircuit) -> None:
    """Pass all 16 steps and start again.

    Args:
        circuit: Step counter.
    """
    steps = [
        edge["Step"] for _ in range(18) for edge in circuit.step_many([{"Clk": 1}, {"Clk": 0}])
    ]
    assert steps == [f"{i % 16:04b}" for i in range(1, 19) for _ in range(2)]


@pytest.mark.parametrize("circuit", ["StepCounter"], indirect=True)
def test_step_counter_clears_at_the_clock_edge(circuit: LogisimCircuit) -> None:
    """Return to step 0 from every step, but not before the rising edge.

    Args:
        circuit: Step counter.
    """
    for step in range(16):
        for _ in range(step):
            clock(circuit)
        assert circuit.step(Clear=1)["Step"] == f"{step:04b}"
        assert circuit.step(Clk=1)["Step"] == "0000"
        circuit.step_many([{"Clk": 0}, {"Clear": 0}])


@pytest.mark.parametrize("circuit", ["StepCounter"], indirect=True)
@pytest.mark.parametrize("control", ["NotHalt", "NotWait"])
def test_step_counter_stops(circuit: LogisimCircuit, control: str) -> None:
    """Hold the step during halt and wait, continue afterwards and reset without a clock.

    Args:
        circuit: Step counter.
        control: Active low control that stops the counter.
    """
    clock(circuit)
    clock(circuit, **{control: 0})
    clock(circuit, **{control: 0})
    assert circuit.step()["Step"] == "0001"
    clock(circuit)
    assert circuit.step()["Step"] == "0010"
    assert circuit.step(NotReset=0)["Step"] == "0000"
