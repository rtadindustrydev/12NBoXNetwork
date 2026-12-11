from __future__ import annotations

import unittest

from brain.model.needle3 import Needle3Adapter, Needle3Unavailable, ToolSpec
from core.resources import CooperativeCancellation


class FakeBackend:
    def __init__(self) -> None:
        self.engine_turn = 0

    def engine(self, request, *, timeout_seconds, cancellation):
        cancellation.check()
        self.engine_turn += 1
        if self.engine_turn == 1:
            return {
                "tool_calls": [
                    {"name": "lookup", "arguments": {"term": "phase two"}}
                ]
            }
        return {"final": "bounded local result"}

    def extract(self, request, *, timeout_seconds, cancellation):
        cancellation.check()
        return {"label": request["text"].upper()}

    def embed(self, request, *, timeout_seconds, cancellation):
        cancellation.check()
        return [[float(len(text)), 1.0] for text in request["texts"]]


class FakeNeedleTests(unittest.TestCase):
    def test_missing_provider_is_lazy_and_explicit(self) -> None:
        adapter = Needle3Adapter()
        self.assertFalse(adapter.available)
        with self.assertRaises(Needle3Unavailable):
            adapter.extract("text", {"type": "object"})

    def test_tool_workflow_requires_approval_and_validates_contracts(self) -> None:
        audit = []
        adapter = Needle3Adapter(backend_factory=FakeBackend, audit_sink=audit.append)
        adapter.register_tool(
            ToolSpec(
                "lookup",
                "Return deterministic local fixture data",
                {
                    "type": "object",
                    "required": ["term"],
                    "properties": {"term": {"type": "string", "minLength": 1}},
                    "additionalProperties": False,
                },
                {
                    "type": "object",
                    "required": ["items"],
                    "properties": {"items": {"type": "array", "items": {"type": "string"}}},
                    "additionalProperties": False,
                },
                lambda arguments, *, timeout_seconds, cancellation: {
                    "items": [arguments["term"]]
                },
            )
        )
        result = adapter.engine("use only the registered local lookup tool")
        self.assertEqual(result, {"final": "bounded local result", "tool_call_count": 1})
        self.assertIn("provider_loaded", [event["event"] for event in audit])
        self.assertIn("tool_invoked", [event["event"] for event in audit])

    def test_external_tool_permission_is_checked_before_invocation(self) -> None:
        invoked = []
        adapter = Needle3Adapter(backend_factory=FakeBackend)
        adapter.register_tool(
            ToolSpec(
                "external",
                "Explicitly approved external action",
                {"type": "object"},
                {"type": "object"},
                lambda arguments, *, timeout_seconds, cancellation: invoked.append(arguments) or {},
                external_action=True,
            )
        )
        with self.assertRaises(PermissionError):
            adapter.engine("run approved-only action")
        self.assertEqual(invoked, [])

    def test_extraction_schema_embeddings_and_similarity_are_validated(self) -> None:
        adapter = Needle3Adapter(backend_factory=FakeBackend)
        schema = {
            "type": "object",
            "required": ["label"],
            "properties": {"label": {"type": "string", "minLength": 1}},
            "additionalProperties": False,
        }
        self.assertEqual(adapter.extract("sample", schema), {"label": "SAMPLE"})
        ranked = adapter.similarity_search("x", ["a", "a much longer text"], limit=2)
        self.assertEqual(len(ranked), 2)
        with self.assertRaises(ValueError):
            adapter.extract("sample", {"type": "object", "required": ["missing"]})
        with self.assertRaises(ValueError):
            adapter.embed(["valid", "sk-abcdefghijklmnopqrstuvwxyz123456"])

    def test_invalid_engine_call_output_and_cancel_are_explicit(self) -> None:
        class InvalidBackend(FakeBackend):
            def engine(self, request, *, timeout_seconds, cancellation):
                return {"unexpected": True}

        with self.subTest("invalid backend contract"):
            with self.assertRaises(ValueError):
                Needle3Adapter(backend_factory=InvalidBackend).engine("bounded request")
        with self.subTest("cancel"):
            cancellation = CooperativeCancellation()
            cancellation.cancel()
            with self.assertRaises(InterruptedError):
                Needle3Adapter(backend_factory=FakeBackend).extract(
                    "text", {"type": "object"}, cancellation=cancellation
                )


if __name__ == "__main__":
    unittest.main()
