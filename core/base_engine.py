# core/base_engine.py
from abc import ABC, abstractmethod
from typing import Any, Dict

class BaseEngine(ABC):
    """
    The absolute standard for all JARVIS Engines.
    Any new capability MUST inherit from this class.
    """
    @property
    @abstractmethod
    def name(self) -> str:
        """Returns the unique routing name for the engine (e.g., 'vision_engine')."""
        pass

    @abstractmethod
    async def initialize(self) -> None:
        """Handles heavy async boot tasks (loading AI models, DB connections)."""
        pass

    @abstractmethod
    async def execute(self, action: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """The main execution bridge for the orchestrator to call."""
        pass