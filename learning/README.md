# Controlled learning

Phase 2 adapts routing only from measured execution outcomes. It does not train
model weights or alter source code. Policy changes require an explicit approval
flag, regression gate, evidence sample threshold, persistent before/after
record, and explicit rollback when desired.
