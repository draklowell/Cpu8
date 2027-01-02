#include "emulator.hpp"

#include <charconv>
#include <iostream>
#include <limits>
#include <string>
#include <string_view>

int main(const int argc, char** argv) {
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

    const std::string tablePath = argv[1];
    const std::string programPath = argv[2];
    uint64_t steps{std::numeric_limits<uint64_t>::max()};
    if (argc >= 4 && std::string_view{argv[3]} != "-1") {
        const std::string_view text{argv[3]};
        const auto* last{text.data() + text.size()};
        const auto [end, error]{std::from_chars(text.data(), last, steps)};
        if (error != std::errc{} || end != last) {
            std::cerr << "Invalid step count: " << text << '\n';
            return 1;
        }
    }
    const std::string verbosityStr = (argc >= 5) ? argv[4] : "TRACE";

    DebugVerbosity verbosity;
    if (verbosityStr == "SILENT")
        verbosity = DebugVerbosity::SILENT;
    else if (verbosityStr == "STEP")
        verbosity = DebugVerbosity::STEP;
    else if (verbosityStr == "TRACE")
        verbosity = DebugVerbosity::TRACE;
    else {
        std::cerr << "Unknown verbosity: " << verbosityStr
                  << " (use SILENT, STEP, or TRACE)\n";
        return 1;
    }

    try {
        CPU cpu{tablePath};
        cpu.loadProgramFromFile(programPath);
        cpu.run(steps, verbosity);
    } catch (const std::exception& e) {
        std::cerr << "Error: " << e.what() << '\n';
        return 1;
    }

    return 0;
}
