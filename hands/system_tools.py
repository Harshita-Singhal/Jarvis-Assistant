import psutil
from core.base_engine import BaseEngine
from typing import Dict, Any

class SystemToolsEngine(BaseEngine):
    @property
    def name(self) -> str: return "system_tools"
    
    async def initialize(self) -> None: pass

    async def execute(self, action: str, params: Dict[str, Any]) -> Dict[str, Any]:
        if action == "get_stats":
            cpu = psutil.cpu_percent()
            ram = psutil.virtual_memory().percent
            return {"status": "success", "data": f"CPU: {cpu}%, RAM: {ram}%"}
        return {"status": "error", "message": "Unknown action"}