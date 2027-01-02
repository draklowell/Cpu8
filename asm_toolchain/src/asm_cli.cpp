#include "Assembler.hpp"
#include "Directives.hpp"
#include "ImageWriter.hpp"
#include "Parser.hpp"
#include "Pass1.hpp"
#include "Serializer.hpp"
#include "Util.hpp"

#include <array>
#include <cerrno>
#include <cstdint>
#include <exception>
#include <iostream>
#include <string>
#include <sys/wait.h>
#include <unistd.h>
#include <vector>

namespace {

void printUsage() {
    std::cout << "Usage: asm_cli [options] <input.asm> [output]\n"
                 "Options:\n"
                 "  -o <file>         Output path (bin or obj)\n"
                 "  --object          Emit relocatable object (.o)\n"
                 "  --no-preprocess   Do not run external preprocessor\n"
                 "  --verbose         Print section size summary\n"
                 "  --help            Show this help message\n";
}

[[nodiscard]] std::string runPreprocessor(const std::string& path) {
    std::array<int, 2> descriptors{};
    if (pipe(descriptors.data()) != 0) {
        throw util::Error{util::ErrorKind::File, "Failed to create preprocessor pipe"};
    }

    const auto child{fork()};
    if (child == 0) {
        close(descriptors[0]);
        if (dup2(descriptors[1], STDOUT_FILENO) == -1) {
            _exit(1);
        }
        if (descriptors[1] != STDOUT_FILENO) {
            close(descriptors[1]);
        }
        execlp("cpp", "cpp", "-E", path.c_str(), static_cast<char*>(nullptr));
        _exit(1);
    }

    close(descriptors[1]);
    if (child < 0) {
        close(descriptors[0]);
        throw util::Error{util::ErrorKind::Assembly,
                          "Failed to invoke preprocessor: cpp"};
    }

    std::string output;
    std::array<char, 4096> buffer{};
    ssize_t count{};
    while ((count = read(descriptors[0], buffer.data(), buffer.size())) != 0) {
        if (count < 0) {
            if (errno == EINTR) {
                continue;
            }
            break;
        }
        output.append(buffer.data(), static_cast<std::size_t>(count));
    }
    close(descriptors[0]);

    int status{};
    while (waitpid(child, &status, 0) == -1) {
        if (errno != EINTR) {
            throw util::Error{util::ErrorKind::Assembly, "Failed to wait for cpp"};
        }
    }
    if (count < 0 || !WIFEXITED(status) || WEXITSTATUS(status) != 0) {
        throw util::Error{util::ErrorKind::Assembly,
                          "Preprocessor failed for file: " + path};
    }

    return output;
}

} // namespace

int main(const int argc, char** argv) {
    bool emitObject = false;
    bool runCpp = true;
    bool verbose = false;
    std::string outputPath;
    std::vector<std::string> positional;

    for (int i = 1; i < argc; ++i) {
        const std::string arg{argv[i]};
        if (arg == "--help") {
            printUsage();
            return 0;
        } else if (arg == "--object") {
            emitObject = true;
        } else if (arg == "--no-preprocess") {
            runCpp = false;
        } else if (arg == "--verbose") {
            verbose = true;
        } else if (arg == "-o") {
            if (!outputPath.empty()) {
                std::cerr << "Output path specified more than once\n";
                return 1;
            }
            if (i + 1 >= argc || !argv[i + 1][0]) {
                std::cerr << "Missing argument after -o\n";
                printUsage();
                return 1;
            }
            outputPath = argv[++i];
        } else if (!arg.empty() && arg[0] == '-' && arg != "-") {
            std::cerr << "Unknown option: " << arg << "\n";
            printUsage();
            return 1;
        } else {
            positional.push_back(arg);
        }
    }

    if (positional.empty()) {
        std::cerr << "Input file is required\n";
        printUsage();
        return 1;
    }

    if (positional.size() > (outputPath.empty() ? 2U : 1U)) {
        std::cerr << "Expected one input file and one output path\n";
        printUsage();
        return 1;
    }
    const auto& inputPath{positional.front()};
    if (positional.size() == 2) {
        outputPath = positional[1];
    }

    if (outputPath.empty()) {
        std::cerr << "Output file is required\n";
        printUsage();
        return 1;
    }

    try {
        util::requireDistinctPaths(inputPath, outputPath);
        asmx::ParseResult parsed;
        if (runCpp) {
            const std::string preprocessed = runPreprocessor(inputPath);
            parsed = asmx::Parser::parseText(preprocessed, inputPath);
        } else {
            parsed = asmx::Parser::parseFile(inputPath);
        }

        asmx::Pass1State state;
        asmx::SectionsScratch scratch;
        asmx::Assembler::pass1(parsed, state, scratch);

        obj::ObjectFile object;
        asmx::Assembler::pass2(parsed, state, scratch, object);

        const auto textSize =
            object.sections.size() > 0 ? object.sections[0].data.size() : 0U;
        const auto rodataSize =
            object.sections.size() > 3 ? object.sections[3].data.size() : 0U;

        if (emitObject) {
            obj::Serializer::writeToFile(outputPath, object);
            std::cout << "Assembled successfully: " << outputPath << "\n";
            if (verbose) {
                std::cout << "   .text size: " << textSize
                          << " bytes, .rodata size: " << rodataSize << " bytes\n";
                std::cout << "   Total ROM image: " << (textSize + rodataSize)
                          << " bytes\n";
            }
            return 0;
        }

        if (!object.sections[1].data.empty()) {
            throw util::Error{util::ErrorKind::Assembly,
                              "Flat ROM output does not support initialized .data. "
                              "Use .rodata for ROM tables."};
        }

        if (!object.reloc_entries.empty()) {
            throw util::Error{util::ErrorKind::Assembly,
                              "Relocations present; use the linker or --object output"};
        }

        constexpr uint32_t kRomSize = 16U * 1024U;
        constexpr uint8_t kRomFill = 0xFFU;

        util::validateAddressRange(".bss", util::kRamBaseAddress,
                                   object.sections[2].bss_size);

        const auto& textSection = object.sections[0];
        const auto& rodataSection = object.sections[3];
        const auto rom{binout::ImageWriter::makeFlatROM(
            textSection.data, rodataSection.data, kRomSize, kRomFill)};
        binout::ImageWriter::writeBIN(outputPath, rom);

        std::cout << "Assembled successfully: " << outputPath << "\n";
        if (verbose) {
            std::cout << "   .text size: " << textSize
                      << " bytes, .rodata size: " << rodataSize << " bytes\n";
            std::cout << "   Total ROM image: " << rom.size() << " bytes\n";
        }

        return 0;
    } catch (const util::Error& err) {
        if (err.loc) {
            const auto& loc{*err.loc};
            std::cerr << "Assembler error at " << loc.file << ':' << loc.pos.line << ':'
                      << loc.pos.col << " -> ";
        } else if (err.kind == util::ErrorKind::Internal) {
            std::cerr << "Unexpected failure: ";
        } else {
            std::cerr << "Error: ";
        }
        std::cerr << err.what() << '\n';
        return 1;
    } catch (const std::exception& ex) {
        std::cerr << "Unexpected failure: " << ex.what() << "\n";
        return 1;
    }
}
