#pragma once

#include <cstddef>

namespace nbox {
bool is_json_object_frame(const char* data, std::size_t length) noexcept;
}
