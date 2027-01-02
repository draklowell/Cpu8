#include "ImageWriter.hpp"
#include "Linker.hpp"
#include "Serializer.hpp"
#include "Util.hpp"

#include <cerrno>
#include <cstdint>
#include <cstdlib>
#include <exception>
#include <iostream>
#include <limits>
#include <string>
#include <string_view>
#include <vector>

namespace {

void printUsage(std::ostream& out = std::cerr) {
    out << "Usage: cpul <out.bin> <in1.o> [in2.o ...]"
           " [--map <file.map>] [--entry <sym>]"
           " [--rom-size N] [--rom-fill 0xFF]\n"
           "  --entry <sym>  Verify a global symbol in ROM (default: main).\n"
           "The linker preserves input order. The CPU starts at 0x0000.\n"
           "Place startup code or a jump to the entry symbol at 0x0000.\n";
}

[[nodiscard]] uint32_t parseUint32(const std::string& value) {
    char* end{};
    errno = 0;
    const auto parsed{std::strtoul(value.c_str(), &end, 0)};
    const bool overflow{errno == ERANGE};
    if (!overflow && (end == value.c_str() || *end != '\0')) {
        throw util::Error{util::ErrorKind::Option,
                          "Invalid numeric value: '" + value + "'"};
    }
    if (overflow || parsed > std::numeric_limits<uint32_t>::max()) {
        throw util::Error{util::ErrorKind::Option,
                          "Numeric value out of range: '" + value + "'"};
    }
    return static_cast<uint32_t>(parsed);
}

[[nodiscard]] uint8_t parseUint8(const std::string& value) {
    const auto parsed{parseUint32(value)};
    if (parsed > 0xFFU) {
        throw util::Error{util::ErrorKind::Option,
                          "ROM fill byte out of range (0-255): '" + value + "'"};
    }
    return static_cast<uint8_t>(parsed);
}

} // namespace

int main(const int argc, char** argv) try {
    if (argc == 2 && std::string_view{argv[1]} == "--help") {
        printUsage(std::cout);
        return 0;
    }

    if (argc < 3) {
        printUsage();
        return 1;
    }

    const std::string output_path = argv[1];

    link::LinkOptions options;
    options.rom_size = 16U * 1024U;
    options.rom_fill = 0xFFU;
    options.entry_symbol = "main";
    options.mapfile = false;

    std::vector<std::string> input_paths;

    for (int i = 2; i < argc; ++i) {
        std::string arg = argv[i];
        if (arg == "--map") {
            if (i + 1 >= argc) {
                std::cerr << "Missing argument for --map\n";
                printUsage();
                return 1;
            }
            options.mapfile = true;
            options.map_path = argv[++i];
        } else if (arg == "--entry") {
            if (i + 1 >= argc) {
                std::cerr << "Missing argument for --entry\n";
                printUsage();
                return 1;
            }
            options.entry_symbol = argv[++i];
        } else if (arg == "--rom-size") {
            if (i + 1 >= argc) {
                std::cerr << "Missing argument for --rom-size\n";
                printUsage();
                return 1;
            }
            options.rom_size = parseUint32(argv[++i]);
        } else if (arg == "--rom-fill") {
            if (i + 1 >= argc) {
                std::cerr << "Missing argument for --rom-fill\n";
                printUsage();
                return 1;
            }
            options.rom_fill = parseUint8(argv[++i]);
        } else if (!arg.empty() && arg[0] == '-') {
            std::cerr << "Unknown option: " << arg << "\n";
            printUsage();
            return 1;
        } else {
            input_paths.push_back(std::move(arg));
        }
    }

    if (input_paths.empty()) {
        std::cerr << "No input object files provided\n";
        printUsage();
        return 1;
    }

    if (options.mapfile) {
        util::requireDistinctPaths(output_path, options.map_path);
    }
    std::vector<obj::ObjectFile> objects;
    objects.reserve(input_paths.size());
    for (const auto& path : input_paths) {
        util::requireDistinctPaths(path, output_path);
        if (options.mapfile) {
            util::requireDistinctPaths(path, options.map_path);
        }
        objects.push_back(obj::Serializer::readFromFile(path));
    }

    const link::LinkedImage image = link::Linker::link(objects, options);

    binout::ImageWriter::writeBIN(output_path, image.rom);

    std::cout << "Linked OK: " << output_path << "\n";
    std::cout << " .text=" << image.text_size << " bytes"
              << " .rodata=" << image.rodata_size << " bytes"
              << " .bss=" << image.bss_size << " bytes"
              << " (ROM=" << image.rom.size() << " bytes)\n";

    return 0;
} catch (const util::Error& err) {
    if (err.kind != util::ErrorKind::Option) {
        std::cerr << "Link error: ";
    }
    std::cerr << err.what() << '\n';
    return 1;
} catch (const std::exception& err) {
    std::cerr << "Unexpected failure: " << err.what() << '\n';
    return 1;
}
