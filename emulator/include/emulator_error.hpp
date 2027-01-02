#pragma once

#include <cstddef>
#include <exception>
#include <optional>
#include <ostream>
#include <string>
#include <string_view>
#include <utility>

namespace emu {

enum class ErrorKind { File, InstructionTable, Program, Option };

struct ErrorLocation {
    std::string path;
    std::optional<std::size_t> line;
};

class Error final : public std::exception {
    ErrorKind kind_;
    std::optional<ErrorLocation> location_;
    std::string message_;

  public:
    Error(const ErrorKind kind, std::string message) noexcept
        : kind_{kind}, message_{std::move(message)} {}

    Error(const ErrorKind kind, const std::string_view message, ErrorLocation location)
        : kind_{kind}, location_{std::move(location)}, message_{message} {
        if (location_->line) {
            message_ += " " + std::to_string(*location_->line) + " in ";
        } else {
            message_ += ": ";
        }
        message_ += location_->path;
    }

    [[nodiscard]] ErrorKind kind() const noexcept { return kind_; }
    [[nodiscard]] const std::optional<ErrorLocation>& location() const noexcept {
        return location_;
    }
    [[nodiscard]] const char* what() const noexcept override {
        return message_.c_str();
    }
};

inline std::ostream& operator<<(std::ostream& out, const Error& error) {
    return out << error.what();
}

}
