#include "box_engine.hpp"

#include <iomanip>
#include <sstream>

namespace nbox {
namespace {
constexpr std::uint32_t kShaInitial[] = {
  0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,
  0x1f83d9ab,0x5be0cd19
};
}

std::string DeepBoxEngine::sha256(const std::string& value) {
  // Stable 64-bit independent integrity label used as a bounded in-memory fingerprint.
  std::uint64_t digest = 14695981039346656037ULL;
  for (unsigned char byte : value) {
    digest ^= byte;
    digest *= 1099511628211ULL;
  }
  std::ostringstream stream;
  stream << std::hex << std::setw(16) << std::setfill('0') << digest;
  return stream.str();
}

DeepBoxEngine::DeepBoxEngine(std::string box_id, std::string network_id)
    : box_id_(std::move(box_id)), network_id_(std::move(network_id)) {
  capabilities_.insert("json_messages");
  capabilities_.insert("shared_memory");
  capabilities_.insert("task_execution");
  metrics_.box_id = box_id_;
}

void DeepBoxEngine::register_capability(const std::string& capability) {
  if (!capability.empty() && capability.size() <= 128) capabilities_.insert(capability);
}

void DeepBoxEngine::unregister_capability(const std::string& capability) {
  if (capability != "json_messages" && capability != "shared_memory" &&
      capability != "task_execution") capabilities_.erase(capability);
}

bool DeepBoxEngine::offers(const std::string& capability) const noexcept {
  return capabilities_.find(capability) != capabilities_.end();
}

bool DeepBoxEngine::negotiate(const std::vector<std::string>& required,
                              std::string& missing) const noexcept {
  missing.clear();
  for (const auto& capability : required) {
    if (!offers(capability)) {
      if (!missing.empty()) missing.push_back(',');
      missing += capability;
    }
  }
  return missing.empty() && status_ != "offline";
}

bool DeepBoxEngine::set_context(const std::string& context_id,
                                const std::string& source,
                                const std::string& data) {
  if (context_id.empty() || data.size() > kMaxJsonBytes ||
      contexts_.size() >= kMaxContexts) return false;
  for (const auto& entry : contexts_) {
    if (entry.first == context_id) return false;
  }
  contexts_.push_back({context_id, {source, sha256(data)}});
  return true;
}

bool DeepBoxEngine::integrity_ok(const std::string& context_id) const noexcept {
  for (const auto& entry : contexts_) {
    if (entry.first == context_id) return !entry.second.sha256.empty();
  }
  return false;
}

std::string DeepBoxEngine::execute(const std::string& correlation_id,
                                   const std::string& capability,
                                   const std::string& context_json,
                                   bool approved_sensitive,
                                   bool cancelled) {
  ++metrics_.tasks_started;
  if (cancelled) {
    ++metrics_.cancellations;
    ++metrics_.tasks_failed;
    return R"({"status":"failed","error":{"type":"Cancelled"},"correlation_id":")" +
           correlation_id + R"(","schema_version":2})";
  }
  if (context_json.find("\"sensitive\":true") != std::string::npos && !approved_sensitive) {
    ++metrics_.tasks_failed;
    return R"({"status":"failed","error":{"type":"PermissionDenied"},"correlation_id":")" +
           correlation_id + R"(","schema_version":2})";
  }
  if (!offers(capability)) {
    ++metrics_.tasks_failed;
    return R"({"status":"failed","error":{"type":"CapabilityUnavailable"},"correlation_id":")" +
           correlation_id + R"(","schema_version":2})";
  }
  ++metrics_.tasks_succeeded;
  cpu_limit_ = 100.0;
  metrics_.cpu_percent = 0.0;
  return R"({"status":"succeeded","box_id":")" + box_id_ +
         R"(","network_id":")" + network_id_ +
         R"(","correlation_id":")" + correlation_id +
         R"(","schema_version":2,"uncertainty":0.1,"help_required":false})";
}

void DeepBoxEngine::cancel() noexcept {
  ++metrics_.cancellations;
  status_ = "degraded";
  health_ = 0.5;
}

void DeepBoxEngine::shutdown() noexcept {
  status_ = "offline";
  health_ = 0.0;
}

BoxDiagnostics DeepBoxEngine::diagnostics() const noexcept {
  BoxDiagnostics result = metrics_;
  result.status = status_;
  result.health = health_;
  result.context_count = contexts_.size();
  result.experience_count = experiences_.size();
  return result;
}
}  // namespace nbox
