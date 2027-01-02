// This is a personal academic project. Dear PVS-Studio, please check it.
// PVS-Studio Static Code Analyzer for C, C++, C#, and Java: https://pvs-studio.com

#include "ImageWriter.hpp"

#include "Util.hpp"

#include <cstdint>
#include <fstream>
#include <string>
#include <vector>

namespace binout {

std::vector<uint8_t> ImageWriter::makeFlatROM(const std::vector<uint8_t>& text,
                                              const std::vector<uint8_t>& rodata,
                                              const uint32_t rom_size,
                                              const uint8_t fill) {
    std::vector<uint8_t> rom;
    rom.reserve(text.size() + rodata.size());
    rom.insert(rom.end(), text.begin(), text.end());
    rom.insert(rom.end(), rodata.begin(), rodata.end());

    if (rom_size != 0U) {
        if (rom.size() > static_cast<std::size_t>(rom_size)) {
            throw util::Error{util::ErrorKind::Image,
                              "ROM image exceeds configured size (" +
                                  std::to_string(rom.size()) + " > " +
                                  std::to_string(rom_size) + ")"};
        }
        rom.resize(static_cast<std::size_t>(rom_size), fill);
    }

    return rom;
}

void ImageWriter::writeBIN(const std::string& path, const std::vector<uint8_t>& rom) {
    std::ofstream file(path, std::ios::binary);
    if (!file.is_open()) {
        throw util::Error{util::ErrorKind::File, "Unable to open output file: " + path};
    }

    file.write(reinterpret_cast<const char*>(rom.data()),
               static_cast<std::streamsize>(rom.size()));
    if (!file) {
        throw util::Error{util::ErrorKind::File,
                          "Failed to write ROM image to: " + path};
    }
}

} // namespace binout
