// This is a personal academic project. Dear PVS-Studio, please check it.
// PVS-Studio Static Code Analyzer for C, C++, C#, and Java: https://pvs-studio.com

#include "InstrEncoding.hpp"

#include "Parser.hpp"
#include "RegisterDependent.hpp"

#include <algorithm>
#include <cctype>
#include <utility>

using OT = asmx::OperandType;
using asmx::Reg;

namespace {
std::vector<OT> Sig(std::initializer_list<OT> v) { return {v}; }
} // namespace

namespace asmx {
const EncodeTable& EncodeTable::get() {
    static const EncodeTable instance{};
    return instance;
}

EncodeTable::EncodeTable() {
    const auto add = [&](Key key, const uint8_t opcode, const uint8_t size,
                         const bool reloc = false) {
        OpcodeSpecs specs{opcode, size, key.signature, reloc, 1};
        table.emplace(std::move(key), std::move(specs));
    };

#define ADD_SIMPLE(mnem, sig_vec, opc, sz) add({mnem, sig_vec}, opc, sz)
#define ADD_MOV(dst, src, opc) add({"mov", {OT::Reg, OT::Reg}, dst, src}, opc, 1)
#define ADD_LDI8(r, opc) add({"ldi", {OT::Reg, OT::Imm8}, r}, opc, 2)
#define ADD_LDI16(r, opc) add({"ldi", {OT::Reg, OT::Imm16}, r}, opc, 3)
#define ADD_LDABS16(r, opc) add({"ld", {OT::Reg, OT::MemAbs16}, r}, opc, 3, true)
#define ADD_STABS16(r, opc)                                                            \
    add({"st", {OT::MemAbs16, OT::Reg}, Reg::Invalid, r}, opc, 3, true)

#include "EncodeTable.inc.hpp"

#undef ADD_SIMPLE
#undef ADD_MOV
#undef ADD_LDI8
#undef ADD_LDI16
#undef ADD_LDABS16
#undef ADD_STABS16
}

const OpcodeSpecs& EncodeTable::resolve(const Instruction& instruction) const {
    Key key{instruction.mnemonic, {}};
    for (char& ch : key.mnemonic) {
        ch = static_cast<char>(std::tolower(static_cast<unsigned char>(ch)));
    }

    const auto& args{instruction.args};
    const bool isImplicit{isImplicitRegMnemonic(key.mnemonic)};
    if (isImplicit) {
        if (args.size() != 1 || args.front().operant_type != OT::Reg) {
            throw util::Error{instruction.loc,
                              "expected one register for instruction '" +
                                  instruction.mnemonic + "'"};
        }
        key.mnemonic += "-" + regToTokenLower(args.front().reg);
    } else {
        for (const auto& arg : args) {
            const auto type{arg.operant_type};
            key.signature.push_back(type == OT::Label ? OT::Imm16 : type);
        }
        if (!args.empty()) {
            key.first = args[0].reg;
        }
        if (args.size() > 1) {
            key.second = args[1].reg;
        }
    }

    if (const auto it{table.find(key)}; it != table.end()) {
        return it->second;
    }
    const bool isKnown{std::any_of(table.begin(), table.end(), [&](const auto& entry) {
        return entry.first.mnemonic == key.mnemonic;
    })};
    if (!isKnown && !isImplicit) {
        throw util::Error{instruction.loc,
                          "unknown instruction '" + instruction.mnemonic + "'"};
    }
    throw util::Error{instruction.loc, "invalid operands for instruction '" +
                                           instruction.mnemonic + "'"};
}

bool EncodeTable::contains(const Key& key) const {
    return table.find(key) != table.end();
}
} // namespace asmx
