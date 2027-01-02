#include "emulator.hpp"

#include <algorithm>
#include <array>
#include <fstream>
#include <iostream>
#include <limits>
#include <sstream>
#include <string_view>

namespace {

bool check(const bool condition, const std::string_view message) {
    if (!condition) {
        std::cerr << message << '\n';
    }
    return condition;
}

void step(CPU& cpu, const std::vector<uint8_t>& program) {
    cpu.setPC(0);
    cpu.loadProgramFromVector(program);
    cpu.executeInstruction();
}

bool testStack(CPU& cpu) {
    cpu.reset();
    bool ok{check(cpu.getSP() == 0, "Reset stack pointer")};
    cpu.setSP(0x4000);
    cpu.pushWord(0xABCD);
    ok &= check(cpu.readWord(0x3FFF) == 0xABCD && cpu.getSP() == 0x3FFE,
                "Stack byte order and address");
    ok &= check(cpu.popWord() == 0xABCD && cpu.getSP() == 0x4000, "Word pop");
    step(cpu, {0x7D, 0x44, 0x55});
    ok &= check(cpu.getPC() == 0x4455 && cpu.getSP() == 0x3FFE, "Call");
    cpu.writeByte(0x4455, 0x84);
    cpu.executeInstruction();
    ok &= check(cpu.getPC() == 3 && cpu.getSP() == 0x4000, "Return");
    return ok;
}

bool testOperations(CPU& cpu) {
    cpu.reset();
    cpu.setZ(0x4001);
    cpu.writeByte(0x4001, 0x9A);
    step(cpu, {0x15});
    bool ok{check((cpu.getX() & 0xFF) == 0x9A, "Indexed load")};

    cpu.setFlags(1, true);
    step(cpu, {0x70});
    ok &= check(cpu.getPC() == 0x4001, "Carry jump taken");
    cpu.setFlags(0, false);
    step(cpu, {0x70});
    ok &= check(cpu.getPC() == 1, "Carry jump not taken");

    cpu.setX(0x4032);
    cpu.setY(0x5041);
    cpu.setZ(0x7060);
    for (uint8_t opcode{0xD5}; opcode <= 0xD9; ++opcode) {
        constexpr std::array<uint8_t, 5> values{0x40, 0x41, 0x50, 0x60, 0x70};
        cpu.setX(static_cast<uint16_t>(0x4000 | values[opcode - 0xD5]));
        step(cpu, {opcode});
        ok &= check(cpu.flagZ(), "Compare selected register");
    }

    step(cpu, {0x0B, 0x1F});
    cpu.setFlags(0, true);
    cpu.setX(0x41);
    step(cpu, {0xDB});
    step(cpu, {0xDC});
    step(cpu, {0x1F, 0x41, 0x00});
    ok &= check(cpu.getX() == 0x41 && cpu.readByte(0x4100) == 0x9F,
                "Flag layout and shift preservation");

    cpu.setX(0xFF);
    cpu.op_nand(0);
    ok &= check(cpu.flagC(), "NAND carry");
    cpu.setX(1);
    step(cpu, {0xA0, 0x00});
    ok &= check(cpu.flagC(), "XOR immediate carry");

    step(cpu, {0xDE, 0x03, 0xAB});
    ok &= check(cpu.executeInstruction() == 0 && cpu.getPC() == 1 && cpu.flagC(),
                "Undefined opcode halts with flags intact");
    return ok;
}

bool testInterrupt(CPU& cpu) {
    cpu.reset();
    cpu.setSP(0x4000);
    cpu.writeWord(0x1C10, 0x4321);
    cpu.writeByte(0x4321, 0x84);
    cpu.writeByte(0, 0x02);
    cpu.writeByte(1, 0x01);
    cpu.executeInstruction();
    cpu.requestInterrupt(0x10);
    bool ok{check(cpu.executeInstruction() == 4 && cpu.getPC() == 2,
                  "Disabled interrupt waits")};
    ok &= check(cpu.executeInstruction() == 11 && cpu.getPC() == 0x4321 &&
                    cpu.readWord(0x3FFF) == 2,
                "Interrupt entry");
    cpu.requestInterrupt(0x10);
    cpu.executeInstruction();
    ok &= check(cpu.getPC() == 2 && cpu.getSP() == 0x4000, "Interrupt return");
    cpu.reset();
    cpu.requestInterrupt(0x10);
    ok &= check(cpu.executeInstruction() == 11 && cpu.getPC() == 0x4321,
                "Reset enables interrupts");
    return ok;
}

bool testProgramLoad(CPU& cpu) {
    constexpr std::size_t addressSpaceSize{65536};
    cpu.loadProgramFromVector(std::vector<uint8_t>(addressSpaceSize, 0xDD));
    try {
        cpu.loadProgramFromVector(std::vector<uint8_t>(addressSpaceSize + 1, 0));
    } catch (const emu::Error& error) {
        return check(error.kind() == emu::ErrorKind::Program && !error.location(),
                     "A vector load reports a program error") &&
               check(cpu.readByte(0) == 0xDD && cpu.readByte(0xFFFF) == 0xDD,
                     "A rejected program leaves memory intact");
    }
    return check(false, "Oversized program rejected");
}

bool testCycles(CPU& cpu, const char* tablePath) {
    std::ifstream table{tablePath};
    std::string line;
    std::getline(table, line);
    std::size_t count{};
    bool ok{true};
    while (std::getline(table, line)) {
        std::istringstream row{line};
        std::array<std::string, 5> fields;
        for (auto& field : fields) {
            std::getline(row, field, ',');
        }
        const auto opcode{static_cast<uint8_t>(std::stoi(fields[0], nullptr, 16))};
        int min{std::numeric_limits<int>::max()};
        int max{};
        for (uint8_t flags{}; flags < 8; ++flags) {
            cpu.reset();
            cpu.loadProgramFromVector({0x0B, static_cast<uint8_t>(flags << 5), opcode});
            cpu.executeInstruction();
            const int cycles{cpu.executeInstruction()};
            min = std::min(min, cycles);
            max = std::max(max, cycles);
        }
        ok &= check(min == std::stoi(fields[4]) && max == std::stoi(fields[3]),
                    fields[2]);
        ++count;
    }
    return check(count == 222, "Expected 222 defined opcodes") && ok;
}

bool testErrorContext() {
    const emu::Error file{
        emu::ErrorKind::File, "Unable to open program", {"image.bin", {}}};
    const emu::Error row{emu::ErrorKind::InstructionTable,
                         "Invalid instruction table row",
                         {"opcodes.csv", 2}};
    std::ostringstream output;
    output << row;
    return check(file.kind() == emu::ErrorKind::File && file.location() &&
                     file.location()->path == "image.bin" && !file.location()->line &&
                     std::string_view{file.what()} ==
                         "Unable to open program: image.bin",
                 "File error context") &&
           check(row.kind() == emu::ErrorKind::InstructionTable && row.location() &&
                     row.location()->path == "opcodes.csv" &&
                     row.location()->line == 2 &&
                     output.str() == "Invalid instruction table row 2 in opcodes.csv",
                 "Instruction table row context");
}

}

int main(const int argc, char** argv) {
    if (argc != 2) {
        return 1;
    }
    CPU cpu{argv[1]};
    bool ok{testStack(cpu)};
    ok &= testOperations(cpu);
    ok &= testInterrupt(cpu);
    ok &= testProgramLoad(cpu);
    ok &= testErrorContext();
    ok &= testCycles(cpu, argv[1]);
    return ok ? 0 : 1;
}
