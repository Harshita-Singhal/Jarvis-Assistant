import asyncio
import os
import sys
import subprocess
from core.base_engine import BaseEngine
from typing import Dict, Any
import time

class AutomationEngine(BaseEngine):
    @property
    def name(self) -> str: 
        return "automation_engine"

    async def initialize(self) -> None:
        self.scripts_dir = os.path.join(os.getcwd(), "sandbox", "dynamic_scripts")
        os.makedirs(self.scripts_dir, exist_ok=True)

    def _run_macro_sync(self, script_path: str):
        """Executes the macro via standard subprocess inside a thread to prevent loop collision."""
        return subprocess.run(
            [sys.executable, script_path],
            capture_output=True,
            text=True,
            timeout=20
        )

    async def execute(self, action: str, params: Dict[str, Any]) -> Dict[str, Any]:
        if action == "execute_script":
            import time
            script_content = params.get("script_content", "")
            if not script_content: 
                return {"status": "error", "message": "No script code provided."}
            
            # Nanosecond timestamp separation prevents dynamic thread collisions entirely
            script_path = os.path.join(self.scripts_dir, f"macro_{time.time_ns()}.py")
            with open(script_path, "w", encoding="utf-8") as f: 
                f.write(script_content)

            try:
                result = await asyncio.to_thread(self._run_macro_sync, script_path)
                
                # Active File Cleanup Routine
                if os.path.exists(script_path):
                    os.remove(script_path)
                
                if result.returncode == 0:
                    output = result.stdout.strip()
                    return {"status": "success", "output": output if output else "Macro executed successfully."}
                else:
                    err = result.stderr.strip() if result.stderr.strip() else result.stdout.strip()
                    return {"status": "error", "message": f"Execution Error: {err}"}
            except Exception as e:
                # Emergency Cleanup Fallback (Ensures wipe even if shell crashes)
                if os.path.exists(script_path):
                    os.remove(script_path)
                return {"status": "error", "message": f"Macro process crash: {str(e)}"}
                
        return {"status": "error", "message": "Unknown automation action."}