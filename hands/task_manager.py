import json
import os
from core.base_engine import BaseEngine
from typing import Dict, Any

class TaskManagerEngine(BaseEngine):
    @property
    def name(self) -> str: return "task_manager"
    
    async def initialize(self) -> None:
        self.db_file = os.path.join(os.getcwd(), "sandbox", "tasks_db.json")
        self._ensure_db()

    def _ensure_db(self) -> dict:
        """Heals the database if it is empty (char 0 error) or corrupted."""
        if not os.path.exists(self.db_file) or os.path.getsize(self.db_file) == 0:
            os.makedirs(os.path.dirname(self.db_file), exist_ok=True)
            with open(self.db_file, "w", encoding="utf-8") as f: 
                json.dump({"tasks": {}}, f)
        
        try:
            with open(self.db_file, "r", encoding="utf-8") as f: 
                return json.load(f)
        except json.JSONDecodeError:
            # If the file is completely broken, reset it to avoid crashes
            with open(self.db_file, "w", encoding="utf-8") as f: 
                json.dump({"tasks": {}}, f)
            return {"tasks": {}}

    async def execute(self, action: str, params: Dict[str, Any]) -> Dict[str, Any]:
        if action == "manage":
            sub = params.get("sub-action", "ls")
            db = self._ensure_db()
            tasks = db["tasks"]
            
            if sub == "add":
                # Compute the next logical sequential key safely without string dependencies
                next_id = max([int(k) for k in tasks.keys() if k.isdigit()] + [0]) + 1
                tid = str(next_id)
                
                tasks[tid] = {"content": params.get("content", ""), "status": "pending", "due": params.get("due_date", "none"), "subtasks": []}
                with open(self.db_file, "w", encoding="utf-8") as f: json.dump(db, f, indent=4)
                return {"status": "success", "data": f"Task #{tid} configured."}
            
            elif sub == "add_subtask":
                pid = str(params.get("target_id", "LATEST"))
                if pid == "LATEST" and tasks: 
                    pid = list(tasks.keys())[-1]
                
                if pid in tasks:
                    if "subtasks" not in tasks[pid]:
                        tasks[pid]["subtasks"] = []
                        
                    # Maintain structural integrity inside nested trees
                    sub_id = f"{pid}.{len(tasks[pid]['subtasks']) + 1}"
                    tasks[pid]["subtasks"].append({
                        "id": sub_id, 
                        "content": params.get("content", ""), 
                        "status": "pending"
                    })
                    
                    with open(self.db_file, "w", encoding="utf-8") as f: 
                        json.dump(db, f, indent=4)
                    return {"status": "success", "data": "Subtask added."}
                else:
                    # STRICT CRITICAL GATEWAY: Stops agent hallucination loops instantly
                    return {"status": "error", "message": f"Target ID Matrix '{pid}' does not exist. Call 'ls' to map valid references."}
            
            elif sub == "ls":
                if not tasks: 
                    return {"status": "success", "data": "No matrix objects found. The list is empty."}
                
                out = "📋 TASKS RUNTIME MATRIX:\n"
                for k, v in tasks.items():
                    # Using .get() ensures it never crashes if a task is missing a due date
                    status = v.get('status', 'pending').upper()
                    due = v.get('due', 'N/A')
                    content = v.get('content', '')
                    
                    # Renders the main task
                    out += f"[{status}] #{k}: {content} | Due: {due}\n"
                    
                    # Renders the subtasks with clean visual tree branching
                    for st in v.get("subtasks", []):
                        st_status = st.get('status', 'pending').upper()
                        st_id = st.get('id', '')
                        st_content = st.get('content', '')
                        
                        out += f"    └─ [{st_status}] #{st_id}: {st_content}\n"
                        
                return {"status": "success", "data": out.strip()}
                
        return {"status": "error", "message": "Unknown task manager action."}