# Core runtime

The Python runtime owns one network identity, a shared 12-box registry, common
memory/state, capability-based routing, and bounded internal messages.
`core/message.schema.json` is the canonical version-1 JSON message contract.
Native C++ and Rust adapters accept the same JSON text framing; their lightweight
frame checks are not a replacement for full schema validation.

Boxes advertise capabilities rather than receiving fixed cognitive roles.
Routing considers advertised capability, health, readiness, and reported
resource pressure. User-facing external actions require explicit approval;
there is no self-modification or model download path.
