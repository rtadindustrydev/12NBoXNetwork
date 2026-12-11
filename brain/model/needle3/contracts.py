from __future__ import annotations

from typing import Any, Protocol

from core.resources import CooperativeCancellation


class NeedleEngineBackend(Protocol):
    def engine(
        self,
        request: dict[str, Any],
        *,
        timeout_seconds: float,
        cancellation: CooperativeCancellation,
    ) -> dict[str, Any]: ...


class NeedleExtractionBackend(Protocol):
    def extract(
        self,
        request: dict[str, Any],
        *,
        timeout_seconds: float,
        cancellation: CooperativeCancellation,
    ) -> dict[str, Any]: ...


class NeedleEmbeddingBackend(Protocol):
    def embed(
        self,
        texts: list[str],
        *,
        timeout_seconds: float,
        cancellation: CooperativeCancellation,
    ) -> list[list[float]]: ...
