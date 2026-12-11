#include "message_contract.hpp"
#include "box_engine.hpp"
#include <cassert>
#include <string>
#include <vector>

int main() {
  constexpr char valid[] = R"({"schema_version":2,"payload":{"text":"{}"}})";
  constexpr char array[] = "[]";
  constexpr char mismatched[] = "{]";
  constexpr char truncated[] = R"({"message":)";

  assert(nbox::is_json_object_frame(valid, sizeof(valid) - 1));
  assert(!nbox::is_json_object_frame(array, sizeof(array) - 1));
  assert(!nbox::is_json_object_frame(mismatched, sizeof(mismatched) - 1));
  assert(!nbox::is_json_object_frame(truncated, sizeof(truncated) - 1));
  assert(!nbox::is_json_object_frame(nullptr, 2));
  nbox::DeepBoxEngine engine("box12", "network-phase4");
  engine.register_capability("planning");
  assert(engine.offers("planning"));
  assert(!engine.offers("not_registered"));
  assert(engine.set_context("ctx-1", "verified", R"({"facts":[]})"));
  assert(engine.integrity_ok("ctx-1"));
  std::string result = engine.execute("corr-1", "planning",
                                      R"({"sensitive":false})", false, false);
  assert(result.find("\"status\":\"succeeded\"") != std::string::npos);
  assert(result.find("\"schema_version\":2") != std::string::npos);
  nbox::BoxDiagnostics diagnostics = engine.diagnostics();
  assert(diagnostics.box_id == "box12");
  assert(diagnostics.tasks_started == 1);
  assert(diagnostics.tasks_succeeded == 1);
}
