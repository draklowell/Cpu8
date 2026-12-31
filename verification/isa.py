import csv
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from verification.netlists import ROOT

TABLE = ROOT / "microcode" / "bin" / "table.csv"
BYTE_REGISTERS = ("ac", "xh", "yl", "yh", "fr", "zl", "zh")
ARITHMETIC_REGISTERS = ("ac", "xh", "yl", "yh", "zl", "zh")
WORD_REGISTERS = {"x": ("xh", "ac"), "y": ("yh", "yl"), "z": ("zh", "zl")}
SIGN = 0x20
NOT_CARRY = 0x40
ZERO = 0x80
CONDITIONS: dict[str, Callable[[int], bool]] = {
    "nz": lambda flags: not flags & ZERO,
    "z": lambda flags: bool(flags & ZERO),
    "nc": lambda flags: bool(flags & NOT_CARRY),
    "c": lambda flags: not flags & NOT_CARRY,
    "p": lambda flags: not flags & SIGN,
    "m": lambda flags: bool(flags & SIGN),
}
ARITHMETIC: dict[str, Callable[[int, int, int], int]] = {
    "add": lambda a, b, carry: a + b,
    "adc": lambda a, b, carry: a + b + carry,
    "sub": lambda a, b, carry: a + (b ^ 0xFF) + 1,
    "sbb": lambda a, b, carry: a + (b ^ 0xFF) + carry,
    "cmp": lambda a, b, carry: a + (b ^ 0xFF) + 1,
    "inc": lambda a, _, carry: a + 1,
    "dec": lambda a, _, carry: a + 0xFF,
    "icc": lambda a, _, carry: a + carry,
    "dcb": lambda a, _, carry: a + 0xFF + carry,
}
LOGIC: dict[str, Callable[[int, int], int]] = {
    "nand": lambda a, b: ~(a & b) & 0xFF,
    "xor": lambda a, b: a ^ b,
    "nor": lambda a, b: ~(a | b) & 0xFF,
    "not": lambda a, _: a ^ 0xFF,
}
UNARY = {"inc", "dec", "icc", "dcb", "not"}


def read_opcodes(table: Path = TABLE) -> dict[str, int]:
    """Read the opcode of every instruction from the generated table.

    Args:
        table: CSV file written by the microcode generator.

    Returns:
        Opcodes keyed by the canonical mnemonic.
    """
    with table.open() as rows:
        return {row["mnemonic"]: int(row["decOpcode"]) for row in csv.DictReader(rows)}


def operand_size(mnemonic: str) -> int:
    """Count the operand bytes that follow an opcode.

    Args:
        mnemonic: Canonical mnemonic.

    Returns:
        Number of bytes.
    """
    return 2 if "[word]" in mnemonic else 1 if "[byte]" in mnemonic else 0


class Program:
    """Machine code under construction in a 64 KiB memory image.

    Args:
        origin: Address of the first instruction.

    Attributes:
        memory: Memory image.
        address: Address of the next byte.
    """

    def __init__(self, origin: int = 0) -> None:
        self.opcodes = read_opcodes()
        self.memory = bytearray(65536)
        self.address = origin

    def emit(self, mnemonic: str, operand: int = 0) -> int:
        """Append one instruction with a big-endian operand.

        Args:
            mnemonic: Canonical mnemonic.
            operand: Byte or word operand, when the instruction has one.

        Returns:
            Address of the opcode.
        """
        start = self.address
        code = bytes([self.opcodes[mnemonic]]) + operand.to_bytes(operand_size(mnemonic))
        self.memory[start : start + len(code)] = code
        self.address = start + len(code)
        return start

    def place(self, address: int, data: bytes) -> None:
        """Store data without moving the instruction address.

        Args:
            address: First address.
            data: Bytes to store.
        """
        self.memory[address : address + len(data)] = data

    def patch(self, instruction: int, operand: int) -> None:
        """Replace the word operand of an earlier instruction, such as a forward jump.

        Args:
            instruction: Address of the opcode.
            operand: New operand.
        """
        self.place(instruction + 1, operand.to_bytes(2))


@dataclass
class Reference:
    """Instruction-level model of the documented architecture.

    Flags keep the layout of the hardware flag register: bit 5 is sign, bit 6 is inverted carry
    and bit 7 is zero. Carry after a subtraction means that no borrow occurred. The stack grows
    down and SP points to the next free byte. Shifts do not change flags, because the flags are
    connected only to the ALU. The carry flag after a logic operation is not specified, so
    unknown_flags marks it until an instruction defines it again.

    Attributes:
        memory: 64 KiB memory.
        registers: Byte registers by name.
        pc: Program counter.
        sp: Stack pointer.
        unknown_flags: Flag bits whose value is not specified.
        is_halted: Whether hlt was executed.
        writes: Memory writes as address, value and mask of specified bits.
        trace: Address and mnemonic of the executed instructions.
    """

    memory: bytearray
    registers: dict[str, int] = field(default_factory=lambda: dict.fromkeys(BYTE_REGISTERS, 0))
    pc: int = 0
    sp: int = 0
    unknown_flags: int = 0
    is_halted: bool = False
    writes: list[tuple[int, int, int]] = field(default_factory=list)
    trace: list[tuple[int, str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.memory = bytearray(self.memory)
        self.mnemonics = {opcode: name for name, opcode in read_opcodes().items()}

    def read_pair(self, name: str) -> int:
        """Read a word register.

        Args:
            name: Register name, including sp and pc.

        Returns:
            The 16-bit value.
        """
        if name in ("sp", "pc"):
            return self.sp if name == "sp" else self.pc
        high, low = WORD_REGISTERS[name]
        return self.registers[high] << 8 | self.registers[low]

    def write_pair(self, name: str, value: int) -> None:
        """Write a word register.

        Args:
            name: Register name, including sp and pc.
            value: New value, truncated to 16 bits.
        """
        value &= 0xFFFF
        if name == "sp":
            self.sp = value
        elif name == "pc":
            self.pc = value
        else:
            high, low = WORD_REGISTERS[name]
            self.registers[high], self.registers[low] = value >> 8, value & 0xFF

    def set_register(self, name: str, value: int) -> None:
        """Load a byte register with a specified value.

        Args:
            name: Register name.
            value: New value.
        """
        self.registers[name] = value
        if name == "fr":
            self.unknown_flags = 0

    def store(self, address: int, value: int, mask: int = 0xFF) -> None:
        """Write memory and record the bus transaction.

        Args:
            address: Address, wrapped to 16 bits.
            value: Byte to write.
            mask: Bits with a specified value.
        """
        self.memory[address & 0xFFFF] = value
        self.writes.append((address & 0xFFFF, value, mask))

    def store_register(self, address: int, name: str) -> None:
        """Write a byte register to memory.

        Args:
            address: Destination address.
            name: Register name.
        """
        mask = 0xFF & ~self.unknown_flags if name == "fr" else 0xFF
        self.store(address, self.registers[name], mask)

    def push(self, value: int) -> None:
        """Write one byte to the stack.

        Args:
            value: Byte to push.
        """
        self.store(self.sp, value)
        self.sp = (self.sp - 1) & 0xFFFF

    def pop(self) -> int:
        """Take one byte from the stack.

        Returns:
            The byte.
        """
        self.sp = (self.sp + 1) & 0xFFFF
        return self.memory[self.sp]

    def push_word(self, value: int) -> None:
        """Push a word so that it lies in memory in big-endian order.

        Args:
            value: Word to push.
        """
        self.push(value & 0xFF)
        self.push(value >> 8)

    def pop_word(self) -> int:
        """Take a big-endian word from the stack.

        Returns:
            The word.
        """
        high = self.pop()
        return high << 8 | self.pop()

    def fetch(self, size: int) -> int:
        """Read bytes at the program counter and advance it.

        Args:
            size: Number of bytes.

        Returns:
            The big-endian value.
        """
        value = 0
        for _ in range(size):
            value = value << 8 | self.memory[self.pc]
            self.pc = (self.pc + 1) & 0xFFFF
        return value

    def update_flags(self, result: int, carry: bool | None) -> None:
        """Set the flags from an ALU result.

        Args:
            result: 8-bit result.
            carry: Carry output, or None when the architecture does not specify it.
        """
        self.registers["fr"] = (
            (SIGN if result & 0x80 else 0)
            | (0 if carry else NOT_CARRY)
            | (ZERO if result == 0 else 0)
        )
        self.unknown_flags = NOT_CARRY if carry is None else 0

    def step(self) -> None:
        """Execute one instruction.

        The operand is always consumed before the condition of a jump or call is evaluated. An
        unknown carry flag must not be used, so programs that depend on it raise ValueError.
        """
        address = self.pc
        mnemonic = self.mnemonics[self.fetch(1)]
        self.trace.append((address, mnemonic))
        operand = self.fetch(operand_size(mnemonic))
        parts = mnemonic.replace("[word]", "W").replace("[byte]", "B").split("-")
        name = parts[0]
        registers = self.registers
        if self.uses_carry(name) and self.unknown_flags:
            raise ValueError(f"{mnemonic} at {address:04X} uses an unspecified carry")

        if name in ("nop", "inte", "intd"):
            return
        if name == "hlt":
            self.is_halted = True
        elif name == "ldi" and parts[1] in registers:
            self.set_register(parts[1], operand)
        elif name == "ldi":
            self.write_pair(parts[1], operand)
        elif name in ("ld", "ldx"):
            source = operand if name == "ld" else self.read_pair("z")
            self.set_register(parts[1], self.memory[source])
        elif name in ("st", "stx"):
            self.store_register(operand if name == "st" else self.read_pair("z"), parts[-1])
        elif name == "mov" and parts[1] in registers and parts[2] in registers:
            unknown = self.unknown_flags if parts[2] == "fr" else 0
            if unknown:
                raise ValueError(f"{mnemonic} at {address:04X} copies an unspecified carry")
            self.set_register(parts[1], registers[parts[2]])
        elif name == "mov":
            self.write_pair(parts[1], self.read_pair(parts[2]))
        elif name == "push" and parts[1] in registers:
            self.store_register(self.sp, parts[1])
            self.sp = (self.sp - 1) & 0xFFFF
        elif name == "push":
            self.push_word(self.read_pair(parts[1]))
        elif name == "pop" and parts[1] in registers:
            self.set_register(parts[1], self.pop())
        elif name == "pop":
            self.write_pair(parts[1], self.pop_word())
        elif name == "shl":
            registers["ac"] = registers["ac"] << 1 & 0xFF
        elif name == "shr":
            registers["ac"] >>= 1
        elif name.removesuffix("i") in ARITHMETIC or name.removesuffix("i") in LOGIC:
            self.calculate(name.removesuffix("i"), parts[1], operand)
        else:
            self.transfer(name, operand)

    def uses_carry(self, name: str) -> bool:
        """Check whether an instruction reads the carry flag.

        Args:
            name: First part of the mnemonic.

        Returns:
            True for instructions that depend on carry.
        """
        is_transfer = name[0] in "jcr" and name[1:].removesuffix("x") in ("nc", "c")
        return is_transfer or name in ("adc", "adci", "sbb", "sbbi", "icc", "dcb")

    def calculate(self, operation: str, register: str, operand: int) -> None:
        """Execute an ALU instruction.

        Args:
            operation: Operation without the immediate suffix.
            register: Source register, or B for an immediate operand.
            operand: Immediate operand.
        """
        value = operand if register == "B" else self.registers[register]
        left, right = (value, 0) if operation in UNARY else (self.registers["ac"], value)
        if operation in LOGIC:
            result = LOGIC[operation](left, right)
            carry = None
        else:
            total = ARITHMETIC[operation](left, right, int(not self.registers["fr"] & NOT_CARRY))
            result, carry = total & 0xFF, total > 0xFF
        self.update_flags(result, carry)
        if operation != "cmp":
            self.registers[register if operation in UNARY else "ac"] = result

    def transfer(self, name: str, operand: int) -> None:
        """Execute a jump, call or return.

        Args:
            name: First part of the mnemonic, such as jnzx, call or rc.
            operand: Target address, when encoded in the instruction.
        """
        condition = {"jmp": "", "jmpx": "", "call": "", "ret": ""}.get(name, name[1:])
        condition = condition.removesuffix("x")
        if condition and not CONDITIONS[condition](self.registers["fr"]):
            return
        if name.startswith("r"):
            self.pc = self.pop_word()
            return
        if name.startswith("c"):
            self.push_word(self.pc)
        self.pc = self.read_pair("z") if name.endswith("x") else operand

    def run(self, limit: int = 100_000) -> None:
        """Execute instructions until hlt.

        Args:
            limit: Largest number of instructions. Exceeding it raises RuntimeError.
        """
        for _ in range(limit):
            if self.is_halted:
                return
            self.step()
        raise RuntimeError("The program does not halt")
