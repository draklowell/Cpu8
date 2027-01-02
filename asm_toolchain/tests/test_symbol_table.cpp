#include "SymbolTable.hpp"

#include <iostream>

int main() {
    asmx::SymbolTable symbols{};
    symbols.declare("declared");

    constexpr uint32_t offset{42};
    for (const auto* name : {"direct", "declared"}) {
        const auto symbol{symbols.define(name, asmx::SectionType::Text, offset)};
        const auto stored{symbols.fnd(name)};
        if (symbol.value != offset || !stored || stored->value != offset) {
            std::cerr << "Incorrect offset for " << name << '\n';
            return 1;
        }
    }
}
