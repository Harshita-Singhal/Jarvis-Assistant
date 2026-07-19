import os
import asyncio
import subprocess
from pathlib import Path
from core.base_engine import BaseEngine
from typing import Dict, Any

class WorkspaceProvider(BaseEngine):
    @property
    def name(self) -> str: return "workspace_provider"

    async def initialize(self) -> None:
        self.sandbox_dir = os.path.join(os.getcwd(), "sandbox")
        os.makedirs(self.sandbox_dir, exist_ok=True)

    async def execute(self, action: str, params: Dict[str, Any]) -> Dict[str, Any]:
        filepath = params.get("filepath", "")
        target_path = Path(os.path.join(self.sandbox_dir, filepath)).resolve()
        
        if not str(target_path).startswith(str(Path(self.sandbox_dir).resolve())):
            return {"status": "error", "output": "SECURITY ACCESS DENIED: Path out of bounds."}

        if action == "read_file":
            if target_path.is_dir():
                return {"status": "error", "output": f"Error: '{filepath}' is a directory, not a file."}
            if not target_path.exists():
                return {"status": "error", "output": "File item not found inside sandbox context."}
            try:
                with open(target_path, "r", encoding="utf-8", errors="ignore") as f:
                    data = f.read()
                return {"status": "success", "output": data}
            except Exception as e:
                return {"status": "error", "output": f"Error reading file: {str(e)}"}
                
        elif action == "search_workspace":
            keyword = params.get("keyword", "")
            if not keyword:
                return {"status": "error", "output": "No search keyword provided."}
                
            matches = []
            try:
                # 100% immune to command injection. Completely runs inside Python's context.
                for root, _, files in os.walk(self.sandbox_dir):
                    for file in files:
                        file_path = os.path.join(root, file)
                        try:
                            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                                for line_num, line in enumerate(f, 1):
                                    if keyword.lower() in line.lower():
                                        matches.append(f"{file} (Line {line_num}): {line.strip()}")
                        except Exception:
                            continue # Gracefully skip locked or unreadable binary files
                            
                return {"status": "success", "output": "\n".join(matches) if matches else "No matches found."}
            except Exception as e:
                return {"status": "error", "output": f"Search engine execution failed: {str(e)}"}

        return {"status": "error", "message": "Unsupported sandboxed target operation."}