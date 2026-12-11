#include "message_contract.hpp"

namespace nbox {
bool is_json_object_frame(const char* data, std::size_t length) noexcept {
  if (data == nullptr || length < 2 || data[0] != '{' || data[length - 1] != '}') {
    return false;
  }
  bool quoted = false;
  bool escaped = false;
  char openings[256];
  std::size_t depth = 0;
  for (std::size_t index = 0; index < length; ++index) {
    const char value = data[index];
    if (quoted) {
      if (escaped) {
        escaped = false;
      } else if (value == '\\') {
        escaped = true;
      } else if (value == '"') {
        quoted = false;
      }
      continue;
    }
    if (value == '"') {
      quoted = true;
    } else if (value == '{' || value == '[') {
      if (depth == sizeof(openings)) {
        return false;
      }
      openings[depth++] = value;
    } else if (value == '}' || value == ']') {
      if (depth == 0 || (value == '}' && openings[depth - 1] != '{') ||
          (value == ']' && openings[depth - 1] != '[')) {
        return false;
      }
      --depth;
    }
  }
  return !quoted && !escaped && depth == 0;
}
}
