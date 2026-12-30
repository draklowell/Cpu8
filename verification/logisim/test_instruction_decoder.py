import xml.etree.ElementTree as ElementTree
from collections import Counter
from collections.abc import Callable, Iterator
from itertools import product
from pathlib import Path

import pytest

from verification.isa import TABLE, read_opcodes
from verification.logisim_bench import MODEL, LogisimCircuit

ADDRESS_BITS = 16
INTERRUPT_IDLE = 1 << 15
LOAD_LINES = {
    0x01: "MemFromD",
    0x02: "SPHFromD",
    0x03: "SPLFromD",
    0x04: "PCHFromD",
    0x05: "PCLFromD",
    0x06: "TmpHFromD",
    0x07: "TmpLFromD",
    0x08: "AccFromD",
    0x0E: "FRFromD",
    0x0F: "IRFromD",
    0x10: "AddrHFromD",
    0x11: "AddrLFromD",
}
DRIVE_LINES = {
    0x01: "MemToD",
    0x02: "SPHToD",
    0x03: "SPLToD",
    0x04: "PCHToD",
    0x05: "PCLToD",
    0x06: "TmpHToD",
    0x07: "TmpLToD",
    0x08: "AccToD",
    0x0E: "FRToD",
    0x0F: "CnstToD",
    0x10: "ALUEnable",
    0x11: "IntAck",
}
CONTROLS: dict[str, Callable[[int], int]] = {
    "FRUpdate": lambda word: ~word >> 4 & 1,
    "ALUCarry": lambda word: word >> 5 & 1,
    "ALUMode": lambda word: word >> 6 & 1,
    "ALUSel": lambda word: pick(word, 17, 18, 11, 12),
    "NotPCInc": lambda word: ~word >> 13 & 1,
    "NotHalt": lambda word: word >> 14 & 1,
    "SCClear": lambda word: ~word >> 15 & 1,
    "NotSPDec": lambda word: ~word >> 16 & 1,
    "AccShRight": lambda word: word >> 21 & 1,
    "AccShLeft": lambda word: word >> 22 & 1,
    "NotSPInc": lambda word: ~word >> 23 & 1,
    "NotAddrDec": lambda word: ~word >> 26 & 1,
    "NotAddrInc": lambda word: ~word >> 27 & 1,
    "FromD": lambda word: pick(word, 20, 7, 0, 1, 2),
    "ToD": lambda word: pick(word, 19, 8, 9, 10, 3),
}
OPCODES = read_opcodes()
UNDEFINED_OPCODES = sorted(set(range(256)) - set(OPCODES.values()))


def pick(word: int, *positions: int) -> int:
    """Collect single bits of a control word into a number.

    Args:
        word: Control word with image 0 in the low byte.
        *positions: Bit positions, most significant first.

    Returns:
        The collected number.
    """
    return int("".join(str(word >> position & 1) for position in positions), 2)


def read_generated_words(directory: Path = TABLE.parent) -> list[int]:
    """Read the generated images in the polarity of the Logisim decoders.

    Args:
        directory: Directory with rom0.bin to rom3.bin.

    Returns:
        One 32-bit control word per address, with image 0 in the low byte.
    """
    images = [(directory / f"rom{i}.bin").read_bytes() for i in range(4)]
    return [a | b << 8 | (c ^ 0x18) << 16 | d << 24 for a, b, c, d in zip(*images, strict=True)]


def read_embedded_words(model: Path = MODEL) -> list[int]:
    """Decode the run-length encoded contents of the four control store ROMs.

    Args:
        model: Logisim file.

    Returns:
        One 32-bit control word per address, with image 0 in the low byte.
    """
    images = []
    path = "circuit[@name='InstructionDecoder']/comp[@name='ROM']/a[@name='contents']"
    for contents in ElementTree.parse(model).iterfind(path):
        header, *runs = (contents.text or "").split("\n", 1)
        assert header == f"addr/data: {ADDRESS_BITS} 8"
        image = bytearray()
        for run in runs[0].split():
            count, _, value = run.rpartition("*")
            image += bytes([int(value, 16)]) * int(count or 1)
        images.append(bytes(image.ljust(1 << ADDRESS_BITS, b"\0")))
    return [int.from_bytes(row, "little") for row in zip(*images, strict=True)]


def find_defined_addresses(words: list[int]) -> list[int]:
    """Follow every instruction until its step counter clears or halts.

    Args:
        words: Control words by address.

    Returns:
        Addresses that a defined instruction can reach, in any flag and interrupt state.
    """
    addresses = []
    for opcode, flags, idle in product(OPCODES.values(), range(8), (0, INTERRUPT_IDLE)):
        for step in range(16):
            address = opcode | flags << 8 | step << 11 | idle
            addresses.append(address)
            if CONTROLS["SCClear"](words[address]) or not CONTROLS["NotHalt"](words[address]):
                break
    return addresses


def select_address(address: int) -> dict[str, int]:
    """Translate a control store address into input levels, with interrupts enabled.

    Args:
        address: Control store address.

    Returns:
        Input levels of the decoder.
    """
    return {
        "Instruction": address & 0xFF,
        "Flags": address >> 8 & 0x7,
        "Step": address >> 11 & 0xF,
        "IntReq": int(not address & INTERRUPT_IDLE),
    }


@pytest.fixture(scope="module")
def words() -> list[int]:
    """Provide the generated control words."""
    return read_generated_words()


@pytest.fixture(scope="module")
def defined(words: list[int]) -> list[int]:
    """Provide the control store addresses of all defined instructions.

    Args:
        words: Generated control words.
    """
    return find_defined_addresses(words)


@pytest.fixture(scope="module")
def decoder() -> Iterator[LogisimCircuit]:
    """Start the decoder once."""
    with LogisimCircuit("InstructionDecoder") as bench:
        yield bench


@pytest.fixture(scope="module")
def cpu() -> Iterator[LogisimCircuit]:
    """Start the complete CPU once, for the reset that the decoder circuit cannot receive."""
    with LogisimCircuit("CPU") as bench:
        yield bench


@pytest.fixture(scope="module")
def outputs(decoder: LogisimCircuit, defined: list[int]) -> dict[int, dict[str, str]]:
    """Drive every defined address into the decoder.

    Args:
        decoder: Decoder circuit.
        defined: Addresses to apply.

    Returns:
        Decoder outputs by address.
    """
    decoder.reset()
    return dict(zip(defined, decoder.step_many([select_address(item) for item in defined])))


def test_every_instruction_terminates(words: list[int], defined: list[int]) -> None:
    """Reach a step clear or a halt within the 16 steps of the counter.

    Args:
        words: Generated control words.
        defined: Reachable addresses.
    """
    last = {address & ~(0xF << 11): address for address in defined}
    assert len(last) == len(OPCODES) * 16
    halting = {address & 0xFF for address in last.values() if not words[address] >> 14 & 1}
    endless = {address & 0xFF for address in last.values() if pick(words[address], 14, 15) == 3}
    assert halting == {OPCODES["hlt"]}
    assert not endless


@pytest.mark.parametrize("image", range(4))
def test_embedded_rom_matches_the_generated_image(
    words: list[int], defined: list[int], image: int
) -> None:
    """Compare the ROM contents of the model with the generator for all defined instructions.

    Args:
        words: Generated control words.
        defined: Reachable addresses.
        image: Number of the ROM.
    """
    embedded = read_embedded_words()
    differences = {
        f"{address:04x}": (f"{embedded[address]:08x}", f"{words[address]:08x}")
        for address in defined
        if (embedded[address] ^ words[address]) >> 8 * image & 0xFF
    }
    assert not differences


@pytest.mark.parametrize("control", CONTROLS)
def test_control_output(words: list[int], outputs: dict[int, dict[str, str]], control: str) -> None:
    """Compare one output with its documented control word bits and polarity.

    Args:
        words: Generated control words.
        outputs: Decoder outputs by address.
        control: Output pin.
    """
    observed = {address: int(levels[control], 2) for address, levels in outputs.items()}
    assert observed == {address: CONTROLS[control](words[address]) for address in outputs}
    assert len(set(observed.values())) > 1


@pytest.mark.parametrize(
    ("code", "lines"), [("FromD", LOAD_LINES), ("ToD", DRIVE_LINES)], ids=["load", "drive"]
)
def test_bus_select_lines_are_one_hot(
    outputs: dict[int, dict[str, str]], code: str, lines: dict[int, str]
) -> None:
    """Activate exactly the line of the bus code, and each line at least once.

    Args:
        outputs: Decoder outputs by address.
        code: Output pin with the bus code.
        lines: Select line of each code. The register file decodes the remaining codes.
    """
    used = Counter()
    for address, levels in outputs.items():
        number = int(levels[code], 2)
        active = [line for line in lines.values() if levels[line] != "0"]
        expected = [line for selected, line in lines.items() if selected == number]
        assert active == expected, f"address {address:04x}"
        used[number] += 1
    assert set(used) == set(range(0x12))


def test_bus_transfers_are_consistent(outputs: dict[int, dict[str, str]]) -> None:
    """Never load a floating bus, copy memory to itself or update flags without the ALU.

    Args:
        outputs: Decoder outputs by address.
    """
    for address, levels in outputs.items():
        is_loading, is_driven = "1" in levels["FromD"], "1" in levels["ToD"]
        assert is_driven or not is_loading, f"address {address:04x}"
        assert levels["MemFromD"] + levels["MemToD"] != "11", f"address {address:04x}"
        assert levels["FRUpdate"] == levels["ALUEnable"], f"address {address:04x}"
        assert levels["FRUpdate"] + levels["FRFromD"] != "11", f"address {address:04x}"
        shifts = levels["AccShLeft"] + levels["AccShRight"]
        assert shifts == "00" or levels["AccToD"] == "1", f"address {address:04x}"


@pytest.mark.bug("BUG-016")
def test_undefined_opcodes_act_as_halt(decoder: LogisimCircuit, words: list[int]) -> None:
    """Halt without loading, driving or counting anything, in every flag and interrupt state.

    Args:
        decoder: Decoder circuit.
        words: Generated control words.
    """
    decoder.reset()
    halt = {name: function(words[OPCODES["hlt"]]) for name, function in CONTROLS.items()}
    states = list(product(UNDEFINED_OPCODES, range(8), (0, 1)))
    replies = decoder.step_many(
        [{"Instruction": opcode, "Flags": flags, "IntReq": irq} for opcode, flags, irq in states]
    )
    differences = {
        name for levels in replies for name, level in halt.items() if int(levels[name], 2) != level
    }
    assert not differences


def test_undefined_opcodes_halt(decoder: LogisimCircuit) -> None:
    """Stop the step counter without a bus transfer.

    Args:
        decoder: Decoder circuit.
    """
    decoder.reset()
    replies = decoder.step_many([{"Instruction": opcode} for opcode in UNDEFINED_OPCODES])
    assert {(item["NotHalt"], item["FromD"], item["ToD"]) for item in replies} == {
        ("0", "00000", "00000")
    }


def request_interrupt(decoder: LogisimCircuit) -> bool:
    """Look at the first step of nop while the interrupt request is active.

    Args:
        decoder: Decoder circuit with the clock low.

    Returns:
        Whether the decoder replaces the fetch by the interrupt opcode.
    """
    levels = decoder.step(Instruction=OPCODES["nop"], Step=0, IntReq=1)
    decoder.step(IntReq=0)
    is_accepted = levels["CnstToD"] + levels["IRFromD"] + levels["SCClear"] == "111"
    is_fetching = levels["PCHToD"] + levels["AddrHFromD"] == "11"
    assert is_accepted != is_fetching
    return is_accepted


def execute_step(decoder: LogisimCircuit, mnemonic: str) -> None:
    """Clock the first microinstruction of an instruction.

    Args:
        decoder: Decoder circuit with the clock low.
        mnemonic: Canonical mnemonic.
    """
    decoder.step_many(
        [{"Instruction": OPCODES[mnemonic], "Step": 0}, {"Clk": 1}, {"Instruction": 0}, {"Clk": 0}]
    )


def test_interrupt_request_is_ignored_when_inactive(decoder: LogisimCircuit) -> None:
    """Fetch the next instruction without a request.

    Args:
        decoder: Decoder circuit.
    """
    decoder.reset()
    levels = decoder.step(Instruction=OPCODES["nop"], Step=0, IntReq=0)
    assert (levels["CnstToD"], levels["PCHToD"], levels["AddrHFromD"]) == ("0", "1", "1")


def test_interrupts_are_masked(decoder: LogisimCircuit) -> None:
    """Accept requests after power-up and inte, and ignore them after intd.

    Args:
        decoder: Decoder circuit.
    """
    decoder.reset()
    observed = [request_interrupt(decoder)]
    for mnemonic in ("intd", "nop", "intd", "inte", "nop", "inte", "intd"):
        execute_step(decoder, mnemonic)
        observed.append(request_interrupt(decoder))
    assert observed == [True, False, False, False, True, True, True, False]


@pytest.mark.parametrize("mnemonic", ["inte", "intd"])
def test_other_instructions_keep_the_interrupt_mask(
    decoder: LogisimCircuit, defined: list[int], mnemonic: str
) -> None:
    """Clock every other microinstruction once and look at the mask again.

    Args:
        decoder: Decoder circuit.
        defined: Reachable addresses.
        mnemonic: Instruction that sets the mask.
    """
    decoder.reset()
    execute_step(decoder, mnemonic)
    switches = {OPCODES["inte"], OPCODES["intd"]}
    for address in defined:
        if address & 0x700 == 0 and address & INTERRUPT_IDLE and address & 0xFF not in switches:
            decoder.step_many([select_address(address), {"Clk": 1}, {"Clk": 0}])
    assert request_interrupt(decoder) == (mnemonic == "inte")


def test_interrupt_entry_ignores_the_request(decoder: LogisimCircuit) -> None:
    """Fetch the first instruction of the handler although the request is still active.

    Args:
        decoder: Decoder circuit.
    """
    decoder.reset()
    states = [{"Instruction": OPCODES["inth"], "Step": step, "IntReq": 1} for step in range(11)]
    replies = decoder.step_many(states)
    assert [step for step, levels in enumerate(replies) if levels["IntAck"] == "1"] == [4]
    assert [step for step, levels in enumerate(replies) if levels["IRFromD"] == "1"] == [10]
    assert replies[10]["MemToD"] + replies[10]["SCClear"] == "11"


@pytest.mark.parametrize(
    "mnemonic",
    ["nop", "inte", pytest.param("intd", marks=pytest.mark.bug("BUG-019"))],
)
def test_reset_enables_interrupts(cpu: LogisimCircuit, mnemonic: str) -> None:
    """Clear the interrupt mask together with the other state of the CPU, as the boards do.

    Args:
        cpu: Complete CPU.
        mnemonic: Instruction that runs before the reset.
    """
    clocks = [{"Clk": level} for _ in range(4) for level in (1, 0)]
    cpu.reset()
    cpu.step_many([{"NotReset": 0, "NotWait": 1}, {"NotReset": 1, "DataIn": OPCODES[mnemonic]}])
    cpu.step_many([*clocks, {"DataIn": OPCODES["nop"]}, *clocks])
    cpu.step_many([{"NotReset": 0}, {"NotReset": 1, "Irq": 1}])
    assert "1" in [levels["IntAck"] for levels in cpu.step_many(clocks * 2)]
