// This is a personal academic project. Dear PVS-Studio, please check it.
// PVS-Studio Static Code Analyzer for C, C++, C#, and Java: https://pvs-studio.com

#pragma once

#include <cstdint>
#include <exception>
#include <filesystem>
#include <optional>
#include <string>
#include <utility>

namespace util {
inline constexpr uint32_t kRamBaseAddress{0x4000};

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

inline void validateAddressRange(const char* name, const uint32_t base,
                                 const uint64_t size) {
    constexpr uint32_t kAddressSpaceSize{0x10000};
    if (base > kAddressSpaceSize || size > kAddressSpaceSize - base) {
        throw Error{ErrorKind::Link,
                    std::string{name} + " exceeds the 16-bit address space"};
    }
}

inline void requireDistinctPaths(const std::filesystem::path& first,
                                 const std::filesystem::path& second) {
    namespace fs = std::filesystem;
    const bool firstExists{fs::exists(first)};
    const bool secondExists{fs::exists(second)};
    if ((!firstExists && fs::is_symlink(first)) ||
        (!secondExists && fs::is_symlink(second))) {
        throw Error{ErrorKind::File, "Cannot resolve dangling symlink"};
    }
    if ((firstExists && secondExists && fs::equivalent(first, second)) ||
        fs::weakly_canonical(fs::absolute(first)) ==
            fs::weakly_canonical(fs::absolute(second))) {
        throw Error{ErrorKind::Option, "Conflicting file paths: " + first.string() +
                                           " and " + second.string()};
    }
}
} // namespace util
