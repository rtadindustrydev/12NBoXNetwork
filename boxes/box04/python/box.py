from core.box_engine import BoxEngine
from core.models import BoxRecord

BOX_ID = "box04"

def create_box(network_id: str, capabilities: list[str] | None = None) -> BoxRecord:
    engine = create_engine(network_id, capabilities)
    return engine.record(BoxRecord(
        box_id=BOX_ID, network_id=network_id, language="python", status="ready",
        capabilities=[],
        resource_usage={"cpu_percent": 0.0, "ram_percent": 0.0},
        comm_endpoint=f"internal://{network_id}/{BOX_ID}", health=1.0, version="1.0.0",
    ))

def create_engine(network_id: str, capabilities: list[str] | None = None) -> BoxEngine:
    engine = BoxEngine(BOX_ID, network_id, capabilities=capabilities or ("decomposition","dependency_analysis"))
    engine.register_handler("task_execution", lambda context: {"box_id": BOX_ID, "processed": True, "data": context["payload"].get("task")})
    return engine
