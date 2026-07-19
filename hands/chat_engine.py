from core.base_engine import BaseEngine
from typing import Dict, Any

class ChatEngine(BaseEngine):
    """
    Hands Module: Routes text-based responses from the LLM Brain 
    directly to the UI Communication Hub.
    """
    @property
    def name(self) -> str:
        # This is the unique routing ID used by the Brain/Registry
        return "chat_engine"

    async def initialize(self) -> None:
        """Any async setup (like loading chat history) would go here."""
        pass

    async def execute(self, action: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """
        Master entry point. When the Brain wants to speak, 
        it triggers the 'respond' action.
        """
        if action == "respond":
            message = params.get("message", "I'm sorry, I couldn't formulate a response.")
            # We return the message in a specific key so the Orchestrator 
            # can automatically push it to the UI chat panel.
            return {"status": "success", "response": message}
            
        return {"status": "error", "message": f"Unknown action: {action}"}