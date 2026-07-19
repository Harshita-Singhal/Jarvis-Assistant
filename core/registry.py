import logging
import asyncio
from typing import Dict
from core.base_engine import BaseEngine

logger = logging.getLogger("JarvisRegistry")

class EngineRegistry:
    def __init__(self):
        self._engines: Dict[str, BaseEngine] = {}

    def register(self, engine: BaseEngine) -> None:
        if engine.name in self._engines:
            logger.warning(f"Engine '{engine.name}' is being overwritten.")
        self._engines[engine.name] = engine
        logger.info(f"Registered Engine: [{engine.name.upper()}]")

    def get(self, name: str) -> BaseEngine:
        engine = self._engines.get(name)
        if not engine:
            raise ValueError(f"CRITICAL: Engine '{name}' is not registered.")
        return engine

    async def initialize_all(self) -> None:
        """Boots all registered engines at the exact same time (concurrently)."""
        tasks = [engine.initialize() for engine in self._engines.values()]
        await asyncio.gather(*tasks)