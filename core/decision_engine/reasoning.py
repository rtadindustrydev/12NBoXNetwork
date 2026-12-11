from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .text import terms
from core.state import reject_secrets
import json


class EvidenceKind(str, Enum):
    VERIFIED_FACT = "verified_fact"
    RETRIEVED = "retrieved"
    MODEL_SUGGESTION = "model_suggestion"
    HYPOTHESIS = "hypothesis"


@dataclass(frozen=True)
class Evidence:
    content: str
    kind: EvidenceKind
    source: str
    confidence: float
    verification_id: str | None = None

    def __post_init__(self) -> None:
        if (
            not isinstance(self.content, str)
            or not self.content.strip()
            or not isinstance(self.source, str)
            or not self.source.strip()
        ):
            raise ValueError("evidence content and source are required")
        if (
            isinstance(self.confidence, bool)
            or not isinstance(self.confidence, (int, float))
            or not 0 <= self.confidence <= 1
        ):
            raise ValueError("evidence confidence must be between 0 and 1")
        if not isinstance(self.kind, EvidenceKind):
            raise ValueError("unsupported evidence kind")
        if self.kind is EvidenceKind.VERIFIED_FACT and not self.verification_id:
            raise ValueError("verified facts require a verification_id")


@dataclass(frozen=True)
class ReasoningResult:
    question: str
    conclusion: str
    context: dict[str, object]
    decomposition: tuple[str, ...]
    logic: tuple[str, ...]
    verified_facts: tuple[Evidence, ...]
    retrieved_information: tuple[Evidence, ...]
    model_suggestions: tuple[Evidence, ...]
    hypotheses: tuple[Evidence, ...]
    supporting_evidence: tuple[Evidence, ...]
    confidence: float
    uncertainty: float
    verification: str


class ReasoningEngine:
    def assess(
        self,
        question: str,
        evidence: list[Evidence],
        *,
        proposed_conclusion: str = "No conclusion was produced.",
        context: dict[str, object] | None = None,
        decomposition: tuple[str, ...] = (),
    ) -> ReasoningResult:
        if (
            not isinstance(question, str)
            or not question.strip()
            or not isinstance(proposed_conclusion, str)
            or not proposed_conclusion.strip()
        ):
            raise ValueError("question and proposed conclusion must be non-empty")
        if context is not None and not isinstance(context, dict):
            raise ValueError("reasoning context must be a JSON object")
        reject_secrets(context or {})
        json.dumps(context or {}, allow_nan=False)
        if any(not isinstance(item, str) or not item for item in decomposition):
            raise ValueError("reasoning decomposition must contain non-empty strings")
        groups = {
            kind: tuple(item for item in evidence if item.kind is kind)
            for kind in EvidenceKind
        }
        claim_terms = terms(proposed_conclusion)
        supporting = tuple(
            item
            for item in evidence
            if claim_terms and claim_terms.intersection(terms(item.content))
        )
        verified_support = [
            item.confidence
            for item in supporting
            if item.kind is EvidenceKind.VERIFIED_FACT
        ]
        if verified_support:
            confidence = sum(verified_support) / len(verified_support)
            verification = "supported_by_verified_fact"
        elif supporting:
            confidence = min(
                0.49,
                sum(item.confidence for item in supporting) / len(supporting),
            )
            verification = "unverified_support"
        else:
            confidence = 0.0
            verification = "unverified_no_support"
        confidence = round(confidence, 6)
        return ReasoningResult(
            question=question,
            conclusion=proposed_conclusion,
            context=dict(context or {}),
            decomposition=decomposition,
            logic=(
                "Evidence support is lexical overlap, not semantic proof.",
                "Only explicitly verification-tagged facts contribute verified confidence.",
            ),
            verified_facts=groups[EvidenceKind.VERIFIED_FACT],
            retrieved_information=groups[EvidenceKind.RETRIEVED],
            model_suggestions=groups[EvidenceKind.MODEL_SUGGESTION],
            hypotheses=groups[EvidenceKind.HYPOTHESIS],
            supporting_evidence=supporting,
            confidence=confidence,
            uncertainty=round(1.0 - confidence, 6),
            verification=verification,
        )
