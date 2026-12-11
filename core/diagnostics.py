from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from collaboration.protocol import CollaborationBus
from core.config import ConfigurationManager
from core.memory import SharedMemory
from core.messaging import InternalCommunicationLayer
from core.registry import BoxRegistry
from core.resources import ResourceMonitor


@dataclass(frozen=True)
class Diagnostic:
    component: str
    status: str
    detail: str
    recovery: str


class RuntimeDiagnostics:
    """Read-only health checks; diagnostics never mutate or conceal failures."""

    def inspect(
        self,
        registry: BoxRegistry,
        memory: SharedMemory,
        monitor: ResourceMonitor,
        *,
        communication: InternalCommunicationLayer | None = None,
        collaboration: CollaborationBus | None = None,
        config: ConfigurationManager | None = None,
    ) -> tuple[Diagnostic, ...]:
        findings: list[Diagnostic] = []
        for box in registry.all():
            if box.status == "offline" or box.health < 0.5:
                findings.append(
                    Diagnostic(
                        f"box:{box.box_id}",
                        "degraded",
                        f"status={box.status}, health={box.health}",
                        "exclude_provider_and_reassign",
                    )
                )
        try:
            integrity = memory.integrity_check()
        except Exception as error:
            integrity = f"error:{type(error).__name__}"
        findings.append(
            Diagnostic(
                "memory",
                "healthy" if integrity == "ok" else "failed",
                integrity,
                "continue" if integrity == "ok" else "pause_writes_and_escalate",
            )
        )
        usage = monitor.usage()
        limits = monitor.limits()
        findings.append(
            Diagnostic(
                "resource_monitor",
                "degraded"
                if not usage["within_budget"]
                or usage["active_components"] >= limits["max_active_components"]
                else "healthy",
                f"active={usage['active_components']}, cpu={usage['cpu_percent']}, ram={usage['ram_bytes']}",
                "throttle_or_pause_low_priority_goals",
            )
        )
        try:
            errors = memory.history("error", limit=20)
        except Exception as error:
            errors = []
            findings.append(
                Diagnostic(
                    "failure_history",
                    "failed",
                    f"error:{type(error).__name__}",
                    "pause_writes_and_escalate",
                )
            )
        else:
            findings.append(
                Diagnostic(
                    "failure_history",
                    "degraded" if errors else "healthy",
                    f"recent_error_records={len(errors)}",
                    "retry_with_bounded_fallback_or_escalate",
                )
            )
        for component, bus in (
            ("internal_bus", communication),
            ("collaboration_bus", collaboration),
        ):
            if bus is None:
                continue
            metrics = bus.metrics()
            status = (
                "degraded"
                if metrics["saturated_mailboxes"] > 0
                else "healthy"
            )
            findings.append(
                Diagnostic(
                    component,
                    status,
                    f"queued_messages={metrics['queued_messages']}",
                    "drain_or_throttle_bus",
                )
            )
        findings.append(
            Diagnostic(
                "scheduler",
                "healthy" if usage["within_budget"] else "degraded",
                f"active_allocations={usage['active_components']}",
                "pause_or_replan_lower_priority_work",
            )
        )
        if config is not None:
            try:
                budget = config.budget()
                findings.append(
                    Diagnostic(
                        "configuration",
                        "healthy",
                        f"mode={config.get('resource_mode', 'BALANCED')}, ram_cap={budget.max_ram_bytes}",
                        "continue",
                    )
                )
            except Exception as error:
                findings.append(
                    Diagnostic(
                        "configuration",
                        "failed",
                        f"error:{type(error).__name__}",
                        "pause_runtime_and_escalate",
                    )
                )
        if len(registry.all()) != 12:
            findings.append(
                Diagnostic(
                    "registry",
                    "failed",
                    f"expected 12 box identities, found {len(registry.all())}",
                    "repair_configuration_and_escalate",
                )
            )
        return tuple(findings)

    @staticmethod
    def healthy(findings: tuple[Diagnostic, ...]) -> bool:
        return all(item.status == "healthy" for item in findings)


class RecoveryAdvisor:
    """Recommend bounded recovery; destructive or external recovery stays human-gated."""

    @staticmethod
    def recommend(findings: tuple[Diagnostic, ...]) -> tuple[dict[str, Any], ...]:
        return tuple(
            {
                "component": finding.component,
                "action": finding.recovery,
                "automatic": finding.recovery in {
                    "exclude_provider_and_reassign",
                    "throttle_or_pause_low_priority_goals",
                },
                "requires_human": finding.status == "failed",
            }
            for finding in findings
            if finding.status != "healthy"
        )
