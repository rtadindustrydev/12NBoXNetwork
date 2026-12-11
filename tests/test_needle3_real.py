from __future__ import annotations

import importlib
import os
import unittest

from brain.model.needle3 import Needle3Adapter

_FACTORY_PATH = os.environ.get("NBOX_NEEDLE3_TEST_FACTORY")
_REAL_FACTORY = None
if _FACTORY_PATH:
    module_name, separator, attribute = _FACTORY_PATH.partition(":")
    if not separator or not module_name or not attribute:
        raise RuntimeError("NBOX_NEEDLE3_TEST_FACTORY must use module:factory syntax")
    _REAL_FACTORY = getattr(importlib.import_module(module_name), attribute)


@unittest.skipUnless(
    _REAL_FACTORY is not None,
    "No real Needle 3 provider factory configured; see docs/NEEDLE3_INTEGRATION.md",
)
class RealNeedleProviderContractTests(unittest.TestCase):
    def test_real_provider_implements_offline_embedding_contract(self) -> None:
        adapter = Needle3Adapter(backend_factory=_REAL_FACTORY)
        vectors = adapter.embed(["phase two integration", "bounded memory"])
        self.assertEqual(len(vectors), 2)
        self.assertTrue(vectors[0])


if __name__ == "__main__":
    unittest.main()
