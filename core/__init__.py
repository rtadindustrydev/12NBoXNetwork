"""Shared runtime for the 12 NBX Network Phase 1 foundation."""

from .models import BoxRecord, Message
from .registry import BoxRegistry

__all__ = ["BoxRecord", "BoxRegistry", "Message"]
