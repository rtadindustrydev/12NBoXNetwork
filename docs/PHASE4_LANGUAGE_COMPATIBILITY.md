# Phase 4 language compatibility

Contract v2 fields are:

- `status`
- `box_id`
- `network_id`
- `correlation_id`
- `schema_version`
- `elapsed_ms`
- `result`
- `uncertainty`
- `help_required`
- `conflicts`
- `context_refs`
- `error`

Python uses `Message.from_dict` and accepts v1/v2 internal messages while
emitting v2 execution responses. C++ and Rust validate JSON framing and expose
box IDs, context integrity, capability negotiation, cancellation, execution,
and diagnostics. C++ and Rust do not use unbounded JSON parsers or third-party
dependencies.

The Rust source is present and logically wired to every box, but Cargo/Rust
verification was unavailable:

```sh
cargo check --workspace
cargo test --workspace
```
