from __future__ import annotations

import json

from .application import RuntimeServices


def main() -> None:
    with RuntimeServices.start() as runtime:
        print(
            json.dumps(
                {
                    "network_id": runtime.network.identity.network_id,
                    "registered_boxes": len(runtime.network.registry.all()),
                    "cognitive_engine": "ready",
                    "needle3_available": runtime.needle3.available,
                    "diagnostics": [
                        {
                            "component": item.component,
                            "status": item.status,
                            "detail": item.detail,
                            "recovery": item.recovery,
                        }
                        for item in runtime.diagnostics.inspect(
                            runtime.network.registry,
                            runtime.memory,
                            runtime.monitor,
                            communication=runtime.communication,
                            collaboration=runtime.collaboration,
                            config=runtime.config,
                        )
                    ],
                    "reduced_resource_mode": runtime.monitor.reduced_mode(runtime.environment),
                    "resource_mode": runtime.mode.mode.value,
                    "context_limit": runtime.mode.context_limit,
                    "environment": runtime.environment.__dict__,
                    "resource_budget": runtime.monitor.limits(),
                },
                indent=2,
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    main()
