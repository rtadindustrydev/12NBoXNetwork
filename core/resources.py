from __future__ import annotations

import os
import math
import platform
import shutil
import subprocess
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class EnvironmentSnapshot:
    os_name: str
    os_release: str
    architecture: str
    cpu_cores: int
    total_ram_bytes: int | None
    available_ram_bytes: int | None
    free_storage_bytes: int
    runtimes: dict[str, bool]


class EnvironmentInspector:
    RUNTIMES = ("python3", "cmake", "g++", "cargo", "rustc")

    @staticmethod
    def _memory() -> tuple[int | None, int | None]:
        values: dict[str, int] = {}
        try:
            with open("/proc/meminfo", encoding="ascii") as source:
                for line in source:
                    name, _, value = line.partition(":")
                    if name in {"MemTotal", "MemAvailable"}:
                        values[name] = int(value.strip().split()[0]) * 1024
        except (OSError, ValueError, IndexError):
            return None, None
        return values.get("MemTotal"), values.get("MemAvailable")

    def inspect(self, path: str | Path = ".") -> EnvironmentSnapshot:
        total, available = self._memory()
        return EnvironmentSnapshot(
            os_name=platform.system(),
            os_release=platform.release(),
            architecture=platform.machine(),
            cpu_cores=os.cpu_count() or 1,
            total_ram_bytes=total,
            available_ram_bytes=available,
            free_storage_bytes=shutil.disk_usage(path).free,
            runtimes={name: shutil.which(name) is not None for name in self.RUNTIMES},
        )


@dataclass(frozen=True)
class ResourceBudget:
    max_cpu_percent: float = 50.0
    max_ram_bytes: int = 256 * 1024 * 1024
    max_active_components: int = 2

    def __post_init__(self) -> None:
        if not 0 < self.max_cpu_percent <= 100:
            raise ValueError("max_cpu_percent must be in (0, 100]")
        if self.max_ram_bytes <= 0 or self.max_active_components < 1:
            raise ValueError("resource budgets must be positive")


class ResourceMonitor:
    def __init__(self, budget: ResourceBudget, *, reduced_ram_threshold: int = 1536 * 1024 * 1024):
        if reduced_ram_threshold <= 0:
            raise ValueError("reduced_ram_threshold must be positive")
        self.budget = budget
        self.reduced_ram_threshold = reduced_ram_threshold
        self._allocations: dict[str, tuple[float, int]] = {}
        self._lock = threading.Lock()

    def reduced_mode(self, snapshot: EnvironmentSnapshot) -> bool:
        ram = (
            snapshot.available_ram_bytes
            if snapshot.available_ram_bytes is not None
            else snapshot.total_ram_bytes
        )
        return ram is not None and ram <= self.reduced_ram_threshold

    def allow_activation(
        self,
        active_count: int,
        estimated_ram_bytes: int,
        estimated_cpu_percent: float = 0.0,
    ) -> bool:
        with self._lock:
            allocated_cpu = sum(cpu for cpu, _ in self._allocations.values())
            allocated_ram = sum(ram for _, ram in self._allocations.values())
            return (
                0 <= active_count
                and active_count + len(self._allocations) < self.budget.max_active_components
                and estimated_ram_bytes >= 0
                and estimated_cpu_percent >= 0
                and allocated_ram + estimated_ram_bytes <= self.budget.max_ram_bytes
                and allocated_cpu + estimated_cpu_percent <= self.budget.max_cpu_percent
            )

    def reserve(
        self,
        allocation_id: str,
        estimated_cpu_percent: float,
        estimated_ram_bytes: int,
    ) -> None:
        if (
            not allocation_id
            or not math.isfinite(estimated_cpu_percent)
            or estimated_cpu_percent < 0
            or estimated_ram_bytes < 0
        ):
            raise ValueError("allocation id and non-negative resource estimates are required")
        with self._lock:
            if allocation_id in self._allocations:
                raise ValueError(f"duplicate resource allocation: {allocation_id}")
            allocated_cpu = sum(cpu for cpu, _ in self._allocations.values())
            allocated_ram = sum(ram for _, ram in self._allocations.values())
            if (
                len(self._allocations) >= self.budget.max_active_components
                or allocated_cpu + estimated_cpu_percent > self.budget.max_cpu_percent
                or allocated_ram + estimated_ram_bytes > self.budget.max_ram_bytes
            ):
                raise RuntimeError("goal exceeds configured runtime resource budget")
            self._allocations[allocation_id] = (
                estimated_cpu_percent,
                estimated_ram_bytes,
            )

    def release(self, allocation_id: str) -> None:
        with self._lock:
            if allocation_id not in self._allocations:
                raise KeyError(allocation_id)
            del self._allocations[allocation_id]

    def limits(self) -> dict[str, int | float]:
        return asdict(self.budget)

    def usage(self) -> dict[str, int | float | bool]:
        with self._lock:
            cpu = sum(value[0] for value in self._allocations.values())
            ram = sum(value[1] for value in self._allocations.values())
            count = len(self._allocations)
            return {
                "active_components": count,
                "cpu_percent": cpu,
                "ram_bytes": ram,
                "within_budget": (
                    count <= self.budget.max_active_components
                    and cpu <= self.budget.max_cpu_percent
                    and ram <= self.budget.max_ram_bytes
                ),
            }

    def update_budget(self, budget: ResourceBudget) -> None:
        if not isinstance(budget, ResourceBudget):
            raise TypeError("budget must be a ResourceBudget")
        with self._lock:
            cpu = sum(value[0] for value in self._allocations.values())
            ram = sum(value[1] for value in self._allocations.values())
            count = len(self._allocations)
            if (
                count > budget.max_active_components
                or cpu > budget.max_cpu_percent
                or ram > budget.max_ram_bytes
            ):
                raise RuntimeError("new resource budget is below active allocations")
            self.budget = budget


class CooperativeCancellation:
    def __init__(self) -> None:
        import threading

        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    def check(self) -> None:
        if self._event.is_set():
            raise InterruptedError("operation cancelled")

    def cancelled(self) -> bool:
        return self._event.is_set()


def run_bounded(
    command: list[str],
    *,
    timeout_seconds: float,
    cancellation: CooperativeCancellation,
    approved: bool,
) -> subprocess.CompletedProcess[str]:
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive")
    if not approved:
        raise PermissionError("explicit user approval is required to run a subprocess")
    cancellation.check()
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    deadline = time.monotonic() + timeout_seconds
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            process.kill()
            stdout, stderr = process.communicate()
            raise subprocess.TimeoutExpired(command, timeout_seconds, stdout, stderr)
        try:
            stdout, stderr = process.communicate(timeout=min(0.05, remaining))
        except subprocess.TimeoutExpired:
            if cancellation.cancelled():
                process.kill()
                process.communicate()
                raise InterruptedError("operation cancelled")
            continue
        cancellation.check()
        return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
