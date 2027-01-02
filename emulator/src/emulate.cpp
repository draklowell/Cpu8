#include "emulator.hpp"

#include <charconv>
#include <iostream>
#include <limits>
#include <string>
#include <string_view>

int main(const int argc, char** argv) try {
    if (argc < 3 || argc > 5) {
        std::cerr << "Usage: " << argv[0]
                  << " <instruction_table.csv> <program.bin> [steps] [verbosity]\n"
                  << "Example:\n"
                  << "  " << argv[0] << " table.csv emu.bin 52 TRACE\n"
                  << "Notes:\n"
                  << "  - Steps default = -1, Verbosity default = TRACE\n"
                  << "  - If steps = -1, runs until HALT.\n"
                  << "  - Verbosity options: SILENT, STEP, TRACE.\n";
        return 1;
    }

    const std::string tablePath{argv[1]};
    const std::string programPath{argv[2]};
    uint64_t steps{std::numeric_limits<uint64_t>::max()};
    if (argc >= 4 && std::string_view{argv[3]} != "-1") {
        const std::string_view text{argv[3]};
        const auto* last{text.data() + text.size()};
        const auto [end, error]{std::from_chars(text.data(), last, steps)};
        if (error != std::errc{} || end != last) {
            throw emu::Error{emu::ErrorKind::Option,
                             "Invalid step count: " + std::string{text}};
        }
    }
    const std::string_view verbosityStr{(argc >= 5) ? argv[4] : "TRACE"};

    const auto verbosity{[verbosityStr]() {
        if (verbosityStr == "SILENT") {
            return DebugVerbosity::SILENT;
        }
        if (verbosityStr == "STEP") {
            return DebugVerbosity::STEP;
        }
        if (verbosityStr == "TRACE") {
            return DebugVerbosity::TRACE;
        }
        throw emu::Error{emu::ErrorKind::Option,
                         "Unknown verbosity: " + std::string{verbosityStr} +
                             " (use SILENT, STEP, or TRACE)"};
    }()};

    CPU cpu{tablePath};
    cpu.loadProgramFromFile(programPath);
    cpu.run(steps, verbosity);
    return 0;
} catch (const emu::Error& error) {
    if (error.kind() != emu::ErrorKind::Option) {
        std::cerr << "Error: ";
    }
    std::cerr << error << '\n';
    return 1;
} catch (const std::exception& error) {
    std::cerr << "Error: " << error.what() << '\n';
    return 1;
}
