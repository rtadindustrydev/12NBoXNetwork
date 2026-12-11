# Phase 4 collaboration

The Phase 4 12-box workflow uses capability negotiation and live registry
selection. Each test request carries:

- source and target identity
- network identity
- versioned request
- correlation ID
- capability
- context references
- cancellation/deadline state
- result/error status

The workflow executes one bounded operation per box, records independent
results, correlates responses, and reports conflicts instead of silently merging
them. Failed or offline boxes can be isolated while eligible boxes continue.
The in-process bus is cooperative and not authenticated cross-process transport.
