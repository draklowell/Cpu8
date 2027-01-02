#include "Assembler.hpp"
#include "Linker.hpp"
#include "SymbolTable.hpp"
#include "Util.hpp"

#include <iostream>
#include <string_view>
#include <vector>

int main() {
    link::LinkOptions options{};
    options.mapfile = false;
    options.rom_size = 0;

    const auto caller{asmx::Assembler::assembleOne(
        ".global main\n.extern target\nmain: .word target")};
    const auto strong{asmx::Assembler::assembleOne(".global target\ntarget: hlt")};
    const auto local{asmx::Assembler::assembleOne("target: .word target")};
    auto weak{local};
    weak.symbols.at(0).bind = static_cast<uint8_t>(asmx::SymbolBinding::Weak);

    if (link::Linker::link({caller, weak}, options).rom !=
            std::vector<uint8_t>{0, 2, 0, 2} ||
        link::Linker::link({caller, weak, weak}, options).rom !=
            std::vector<uint8_t>{0, 2, 0, 2, 0, 2} ||
        link::Linker::link({caller, weak, strong}, options).rom !=
            std::vector<uint8_t>{0, 4, 0, 4, 0xDD} ||
        link::Linker::link({caller, strong, weak}, options).rom !=
            std::vector<uint8_t>{0, 2, 0xDD, 0, 2} ||
        link::Linker::link({caller, local, strong}, options).rom !=
            std::vector<uint8_t>{0, 4, 0, 2, 0xDD}) {
        std::cerr << "Incorrect symbol binding in linked ROM\n";
        return 1;
    }

    auto missing{local};
    missing.symbols.at(0).section_index = -1;
    try {
        static_cast<void>(link::Linker::link({caller, missing, strong}, options));
    } catch (const util::Error& error) {
        if (error.kind == util::ErrorKind::Link &&
            std::string_view{error.what()}.find("target") != std::string_view::npos) {
            return 0;
        }
        throw;
    }
    std::cerr << "Undefined local symbol resolved to a global definition\n";
    return 1;
}
