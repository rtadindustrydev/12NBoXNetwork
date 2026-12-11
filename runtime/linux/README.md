# Linux runtime

The Python Phase 1 runtime and CMake native adapter targets are the validated
Linux path. Resource discovery uses `/proc/meminfo` when available and reports
unknown RAM rather than inventing a capacity.
