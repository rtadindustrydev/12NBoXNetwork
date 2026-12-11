#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <unordered_set>
#include <vector>

namespace nbox {

struct BoxDiagnostics {
  std::string box_id;
  std::string status = "ready";
  std::string version = "4.0.0";
  double health = 1.0;
  double cpu_percent = 0.0;
  std::uint64_t ram_bytes = 0;
  std::uint64_t tasks_started = 0;
  std::uint64_t tasks_succeeded = 0;
  std::uint64_t tasks_failed = 0;
  std::uint64_t cancellations = 0;
  std::size_t context_count = 0;
  std::size_t experience_count = 0;
};

class DeepBoxEngine {
 public:
  DeepBoxEngine(std::string box_id, std::string network_id);

  void register_capability(const std::string& capability);
  void unregister_capability(const std::string& capability);
  bool offers(const std::string& capability) const noexcept;
  bool negotiate(const std::vector<std::string>& required,
                 std::string& missing) const noexcept;
  bool set_context(const std::string& context_id, const std::string& source,
                   const std::string& data);
  bool integrity_ok(const std::string& context_id) const noexcept;
  std::string execute(const std::string& correlation_id,
                      const std::string& capability,
                      const std::string& context_json,
                      bool approved_sensitive,
                      bool cancelled);
  void cancel() noexcept;
  void shutdown() noexcept;
  BoxDiagnostics diagnostics() const noexcept;

 private:
  static constexpr std::size_t kMaxContexts = 32;
  static constexpr std::size_t kMaxExperiences = 1024;
  static constexpr std::size_t kMaxJsonBytes = 65536;
  struct ContextEntry {
    std::string source;
    std::string sha256;
  };
  std::string box_id_;
  std::string network_id_;
  std::string status_ = "ready";
  double health_ = 1.0;
  double cpu_limit_ = 100.0;
  std::unordered_set<std::string> capabilities_;
  BoxDiagnostics metrics_;
  std::vector<std::pair<std::string, ContextEntry>> contexts_;
  std::vector<std::string> experiences_;

  static std::string sha256(const std::string& value);
};

}  // namespace nbox
