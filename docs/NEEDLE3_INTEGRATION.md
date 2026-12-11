# Needle 3 integration boundary

## Provider status

No Needle 3 SDK, published interface definition, package, model, or provider
configuration was supplied or installed in this environment. This project
therefore does **not** invent vendor classes, method names, install commands,
or model paths. `Needle3Adapter` defines a local replaceable provider contract
and raises `Needle3Unavailable` when no provider factory is explicitly
installed. Core orchestration starts and runs without it.

## Local adapter contract

An application may pass an explicitly reviewed local `backend_factory` whose
object implements three methods:

- `engine(request, *, timeout_seconds, cancellation) -> JSON object`
- `extract(request, *, timeout_seconds, cancellation) -> JSON object`
- `embed(request, *, timeout_seconds, cancellation) -> list[list[number]]`

This is the project's Python protocol, **not a claim about a Needle 3 vendor
API**. No network download or implicit module import happens. The local adapter
provides bounded multi-step tool calling, tool argument/result schema checks,
explicit approval for tools marked external, structured extraction validation,
vector dimensionality/finite-number checks, and cosine-similarity ranking.
Each provider must itself honor the supplied deadline and cancellation token;
Python cannot safely preempt a synchronous in-process provider.

Tool schemas support a deliberately limited JSON Schema subset listed in
`brain/model/needle3/schema.py`; unsupported keywords fail visibly instead of
being silently ignored. Audit callbacks contain event/tool metadata, not prompts
or tool arguments. A runtime may send those records to shared experience
memory.

## Tests

Fake contract tests are isolated in `tests/test_needle3_fake.py`; they validate
the adapter mechanics only and do not claim model quality or vendor
compatibility. Real provider checks are isolated in `tests/test_needle3_real.py`
and are skipped unless an integrator supplies a reviewed factory as
`NBOX_NEEDLE3_TEST_FACTORY=package.module:factory_name`. No provider was
configured for this Phase 2 validation, so the real-provider test is a skip,
not a pass.
