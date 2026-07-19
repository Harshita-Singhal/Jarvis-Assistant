import asyncio
from datetime import datetime
from rich.console import Console
from rich.panel import Panel
from rich.text import Text

class JarvisTerminalUI:
    def __init__(self):
        self.console = Console()
        self.thought_log = []
        self.chat_history = []

    def log_thought(self, message: str):
        """Logs kernel activity into the standard terminal screen output."""
        ts = datetime.now().strftime("%H:%M:%S")
        self.thought_log.append(f"[{ts}] > {message}")
        if len(self.thought_log) > 10: 
            self.thought_log.pop(0)
        
        self.console.print(f"[bright_black][{ts}][/bright_black] [green]⚙️ {message}[/green]")

    def add_chat(self, sender: str, message: str):
        """Displays formatted text message windows inside structured panels."""
        self.chat_history.append((sender, message))
        if len(self.chat_history) > 12: 
            self.chat_history.pop(0)

        color = "cyan" if sender == "JARVIS" else "bright_magenta" if sender == "USER" else "red"
        panel = Panel(
            Text(message, style=color), 
            title=f"[bold]{sender}[/bold]", 
            border_style=color,
            expand=False
        )
        self.console.print(panel)

    async def run(self):
        """Keeps the UI loop processing concurrently in a passive manner."""
        while True:
            await asyncio.sleep(1)