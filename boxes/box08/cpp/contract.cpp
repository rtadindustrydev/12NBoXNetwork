#include "message_contract.hpp"
#include "box_engine.hpp"
#include <cstddef>

namespace { constexpr std::size_t kMaxMessageBytes = 65536; }
static nbox::DeepBoxEngine engine("box08", "shared-network");

extern "C" const char* nbox_box08_id() noexcept { return "box08"; }
extern "C" int nbox_box08_accept_json_message(const char* data, std::size_t length) noexcept {
  return length <= kMaxMessageBytes && nbox::is_json_object_frame(data, length) ? 1 : 0;
}
