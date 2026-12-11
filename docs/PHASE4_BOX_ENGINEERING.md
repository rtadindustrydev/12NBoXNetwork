# Phase 4 box engineering

The twelve boxes expose dynamic capabilities rather than fixed roles:

1. `box01`: input and state processing
2. `box02`: understanding and classification
3. `box03`: context retrieval and semantic search
4. `box04`: decomposition and dependencies
5. `box05`: reasoning and hypothesis checks
6. `box06`: planning and resource fit
7. `box07`: collaboration and negotiation
8. `box08`: execution and side-effect validation
9. `box09`: evaluation and output validation
10. `box10`: aggregation and conflict resolution
11. `box11`: memory updates and provenance
12. `box12`: synthesis and final output

These names are capability defaults only. A capability can be registered or
selected dynamically, and no implementation is hardcoded as a separate agent.

Python `BoxEngine` implements state, lifecycle, handler dispatch, context,
experience, cancellation, output validation, events, and diagnostics. C++ and
Rust provide matching bounded engine primitives.
