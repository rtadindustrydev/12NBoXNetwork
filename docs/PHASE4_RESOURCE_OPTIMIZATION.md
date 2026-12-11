# Phase 4 resource optimization

LIGHT, BALANCED, and FULL remain runtime choices. Phase 4 engines preserve
bounds:

- maximum JSON frame: 65,536 bytes
- maximum context refs per engine: 32
- maximum retained experiences: 1,024
- maximum event history: 256
- execution handlers are bounded by cancellation and external approval
- C++ and Rust avoid dynamic heap models beyond fixed vector/map state
- no model is mandatory or downloaded

Observed Linux AArch64 host:

- 8 logical CPUs
- 5,861,752 KiB total RAM
- 791,044 KiB available RAM during verification
- Python 3.13.5
- runtime startup 1.2742 seconds
- peak child RSS 17,528 KiB

This is not an Android/low-RAM device benchmark.
