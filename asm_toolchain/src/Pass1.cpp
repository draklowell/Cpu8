// This is a personal academic project. Dear PVS-Studio, please check it.
// PVS-Studio Static Code Analyzer for C, C++, C#, and Java: https://pvs-studio.com

#include "Assembler.hpp"
#include "Directives.hpp"
#include "InstrEncoding.hpp"

#include <variant>

namespace asmx {
namespace {
[[nodiscard]] uint32_t selectLocationCounter(const Pass1State& state,
                                             const SectionType section) {
    switch (section) {
    case SectionType::Text:
        return state.lc_text;
    case SectionType::Data:
        return state.lc_data;
    case SectionType::Bss:
        return state.lc_bss;
    case SectionType::RoData:
        return state.lc_rodata;
    case SectionType::None:
        break;
    }
    throw util::Error{util::ErrorKind::Internal,
                      "Invalid section for location counter"};
}

void syncScratchCounters(const Pass1State& state, SectionsScratch& scratch) noexcept {
    scratch.text.lc = state.lc_text;
    scratch.data.lc = state.lc_data;
    scratch.bss.lc = state.lc_bss;
    scratch.rodata.lc = state.lc_rodata;
}
} // namespace
void Assembler::pass1(const ParseResult& result, Pass1State& state,
                      SectionsScratch& scratch) {
    state.current = SectionType::Text;
    state.lc_text = 0;
    state.lc_data = 0;
    state.lc_bss = 0;
    state.lc_rodata = 0;
    state.symbol_table = SymbolTable{};
    scratch = SectionsScratch{};

    const EncodeTable& encode_table = EncodeTable::get();

    for (std::size_t i = 0; i < result.lines.size(); ++i) {
        const auto& line{result.lines[i]};
        if (const auto* label = std::get_if<Label>(&line)) {
            Symbol& sym = state.symbol_table.declare(label->name);
            if (sym.defined) {
                throw util::Error(label->loc,
                                  "redefinition of symbol '" + label->name + "'");
            }

            sym.section = state.current;
            sym.value = selectLocationCounter(state, state.current);
            sym.defined = true;
        } else if (const auto* directive = std::get_if<Directive>(&line)) {
            const auto item_count{scratch.text.items.size()};
            Directives::handlePass1(*directive, state, scratch);
            if (scratch.text.items.size() != item_count) {
                scratch.text.items.back().line_index = i;
            }
        } else if (const auto* inst = std::get_if<Instruction>(&line)) {
            if (state.current != SectionType::Text) {
                throw util::Error(inst->loc,
                                  "instructions are only allowed in .text section");
            }

            const auto& specs{encode_table.resolve(*inst)};
            for (const auto& arg : inst->args) {
                if (!arg.label.empty()) {
                    state.symbol_table.declare(arg.label);
                }
            }
            state.lc_text += specs.size;
            scratch.text.lc = state.lc_text;
        }
    }

    syncScratchCounters(state, scratch);
}

} // namespace asmx
