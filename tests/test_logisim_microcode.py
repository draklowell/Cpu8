import xml.etree.ElementTree as ElementTree

import pytest

from dragonfly import ROOT

MICROCODE_DIR = ROOT / "microcode" / "bin"
ROM_SIZE = 65536
ROM_LOCATIONS = ["(510,360)", "(520,600)", "(520,840)", "(530,1080)"]
LOGISIM_INVERTED_BITS = [0x00, 0x00, 0x18, 0x00]


def decode_contents(contents: str) -> bytes:
    """Decode the ROM contents stored in a Logisim circuit file.

    Args:
        contents: Text with a header line and run-length encoded hexadecimal words.

    Returns:
        ROM image, where omitted trailing words are zero.
    """
    image = bytearray()
    for token in contents.split("\n", 1)[1].split():
        count, _, word = token.rpartition("*")
        image += bytes([int(word, 16)]) * int(count or 1)
    return bytes(image.ljust(ROM_SIZE, b"\0"))


@pytest.fixture(scope="module")
def logisim_roms() -> dict[str, bytes]:
    """Map the location of each ROM in the Logisim CPU model to its image."""
    circuits = ElementTree.parse(ROOT / "logisim" / "main.circ").getroot()
    return {
        component.attrib["loc"]: decode_contents(attribute.text or "")
        for component in circuits.iterfind("circuit[@name='InstructionDecoder']/comp[@name='ROM']")
        for attribute in component.iterfind("a[@name='contents']")
    }


@pytest.mark.parametrize("index", range(4))
def test_logisim_rom_matches_generated_image(logisim_roms: dict[str, bytes], index: int) -> None:
    """Compare a Logisim ROM with its generated image, including the unused addresses."""
    generated = (MICROCODE_DIR / f"rom{index}.bin").read_bytes()
    expected = bytes(word ^ LOGISIM_INVERTED_BITS[index] for word in generated)
    differences = [
        address
        for address in range(ROM_SIZE)
        if logisim_roms[ROM_LOCATIONS[index]][address] != expected[address]
    ]
    assert not differences
