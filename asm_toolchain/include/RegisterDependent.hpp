// This is a personal academic project. Dear PVS-Studio, please check it.
// PVS-Studio Static Code Analyzer for C, C++, C#, and Java: https://pvs-studio.com

#pragma once

#include "InstrEncoding.hpp"

#include <string>
#include <string_view>
#include <unordered_set>

namespace asmx {
[[nodiscard]] inline std::string regToTokenLower(const Reg r) {
    switch (r) {
    case Reg::AC:
        return "ac";
    case Reg::XH:
        return "xh";
    case Reg::YL:
        return "yl";
    case Reg::YH:
        return "yh";
    case Reg::FR:
        return "fr";
    case Reg::ZL:
        return "zl";
    case Reg::ZH:
        return "zh";
    case Reg::SP:
        return "sp";
    case Reg::PC:
        return "pc";
    case Reg::X:
        return "x";
    case Reg::Y:
        return "y";
    case Reg::Z:
        return "z";
    case Reg::Invalid:
        break;
    }
    return "";
}

[[nodiscard]] inline bool isImplicitRegMnemonic(const std::string_view mnemonic_lower) {
    static const std::unordered_set<std::string_view> mnemonics = {
        "push", "pop", "add", "sub", "nand", "xor", "nor", "adc", "sbb",
        "inc",  "dec", "icc", "dcb", "not",  "cmp", "ldx", "stx"};
    return mnemonics.count(mnemonic_lower) != 0;
}
} // namespace asmx
