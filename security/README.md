# Safety boundaries

- Internal communication is bounded by message count and UTF-8 byte length.
- Goal allocations enforce configured CPU, RAM, and active-component caps.
- External actions require explicit approval through `ExternalActionPermission`.
- Memory/configuration reject secret-like fields; use an OS secret store in a
  future phase rather than persisting credentials here.
- Subprocess execution requires explicit approval and is timeout-bounded;
  cancellation stops an active child process, but cannot forcibly stop
  arbitrary Python code.
- The runtime does not write or execute modifications to its own source.
