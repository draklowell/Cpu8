// This is a personal academic project. Dear PVS-Studio, please check it.
// PVS-Studio Static Code Analyzer for C, C++, C#, and Java: https://pvs-studio.com

#pragma once

#include <cstdint>
#include <exception>
#include <optional>
#include <string>
#include <utility>

namespace util {
/**
 * Saves position in asm code with error
 */
struct SourcePos {
    uint32_t line{1}, col{1};
};

/**
 * Stores full location with error
 * including file and position in code
 */
struct SourceLoc {
    std::string file;
    SourcePos pos;
};

enum class ErrorKind { Assembly, Link, Object, Image, File, Option, Internal };

class Error final : public std::exception {
    std::string message_;

  public:
    ErrorKind kind;
    std::optional<SourceLoc> loc;

    Error(const ErrorKind kind, std::string message) noexcept
        : message_{std::move(message)}, kind{kind} {}

    Error(const SourceLoc& source, std::string message)
        : message_{std::move(message)}, kind{ErrorKind::Assembly}, loc{source} {}

    [[nodiscard]] const char* what() const noexcept override {
        return message_.c_str();
    }
};
} // namespace util
