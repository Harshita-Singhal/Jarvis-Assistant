import asyncio
import re
import shutil
import logging
import tkinter as tk
from tkinter import messagebox
from typing import Dict, Any
from core.registry import EngineRegistry
from core.llm_client import JarvisBrain

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("JarvisOrchestrator")
logging.getLogger("httpx").setLevel(logging.WARNING)

class JarvisOrchestrator:
    def __init__(self, registry: EngineRegistry, ui):
        self.registry = registry
        self.ui = ui
        self.event_queue = asyncio.Queue()
        self.brain = JarvisBrain()
        self.is_running = False
        self.interrupted = False
        self.is_processing = False

    async def submit_command(self, user_input: str):
        user_input_clean = user_input.lower().strip()
        
        # Log prompt to GUI chat immediately so offline actions show up
        self.ui.add_chat("USER", user_input)
        
        # 1. EMERGENCY OVERRIDE GATEKEEPER
        if user_input_clean in ["stop", "quiet", "shut up", "cancel"]:
            self.interrupted = True
            self.ui.log_thought(">>> EMERGENCY OVERRIDE TRIGGERED <<<")
            
            voice_engine = self.registry.get("voice_engine")
            if voice_engine:
                await voice_engine.execute("stop", {})
                
            self.ui.add_chat("JARVIS", "Standing down. Task aborted.")
            self.is_processing = False
            return 
            
        # 2. INTERCEPT AND EVALUATE LOCAL BYPASS (Fully Dynamic)
        local_plan = self._local_fastpath_router(user_input)
        
        if local_plan:
            self.ui.log_thought("Local Intent matched. Executing offline bypass matrix...")
            self.is_processing = True
            await self.execute_plan(local_plan)
        else:
            # 3. STANDARD CLOUD ROUTING
            self.ui.log_thought("Complex request detected. Pushing to processing queue...")
            await self.event_queue.put({"source": "user", "payload": user_input})

    def _trigger_native_permission_box(self, target: str, action: str) -> bool:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        response = messagebox.askyesno(
            "🛡️ JARVIS SYSTEM SECURITY BARRIER",
            f"Access Security Warning:\n\nAutonomous module [{target.upper()}] requested authorization to execute operation pipeline: [{action.upper()}].\n\nDo you grant permission to run this script?"
        )
        root.destroy()
        return response

    def _trigger_options_box(self, question: str, options: list) -> str:
        root = tk.Tk()
        root.title("JARVIS - Input Matrix Adjustment")
        root.attributes("-topmost", True)
        root.configure(bg="#0a0a0a")
        
        window_width, window_height = 420, 420
        screen_width, screen_height = root.winfo_screenwidth(), root.winfo_screenheight()
        x = int((screen_width / 2) - (window_width / 2))
        y = int((screen_height / 2) - (window_height / 2))
        root.geometry(f"{window_width}x{window_height}+{x}+{y}")
        
        result = [None] 
        tk.Label(root, text=question, fg="cyan", bg="#0a0a0a", font=("Consolas", 11, "bold"), wraplength=360).pack(pady=15, padx=20)
        
        # 1. ADD AN ACTIVE TEXT ENTRY BUFFER
        tk.Label(root, text="Specify details (Optional):", fg="gray", bg="#0a0a0a", font=("Consolas", 9)).pack(pady=2)
        entry_var = tk.StringVar()
        entry_field = tk.Entry(root, textvariable=entry_var, bg="#111111", fg="white", insertbackground="cyan", font=("Consolas", 10), relief=tk.FLAT, width=35)
        entry_field.pack(pady=5)
        entry_field.focus_set()

        def on_click(choice):
            user_spec = entry_var.get().strip()
            if user_spec:
                # Merge the button selection with the specific typing target parameters!
                result[0] = f"{choice} named '{user_spec}'"
            else:
                result[0] = choice
            root.destroy()
            
        # Bind the Enter key to automatically submit via the text entry buffer
        root.bind('<Return>', lambda event: on_click("Target Query"))

        for opt in options:
            btn = tk.Button(root, text=opt, command=lambda c=opt: on_click(c), 
                            bg="#111111", fg="white", font=("Consolas", 10), 
                            activebackground="cyan", activeforeground="black", relief=tk.FLAT)
            btn.pack(fill=tk.X, padx=40, pady=4)
            
        root.mainloop()
        return result[0]

    async def _process_loop(self):
        while self.is_running:
            event = await self.event_queue.get()
            if event["source"] == "user":
                self.is_processing = True 
                
                # 1. INITIALIZE CONTEXT
                user_goal = event["payload"]
                context_memory = [] # This is your "Context Accumulator"
                
                # 2. THE RECURSIVE LOOP
                for attempt in range(5):
                    await asyncio.sleep(2) # Limit attempts to prevent infinite loops
                    # Feed the history into the brain
                    prompt = f"Goal: {user_goal}. Previous Actions/Results: {context_memory}. What is the next logical step?"
                    
                    plan = await self.brain.get_execution_plan(prompt)
                    
                    # Check for explicit completion
                    if plan.get("complete", False):
                        break
                    
                    # Execute and capture the result
                    results = await self.execute_plan(plan)
                    
                    # IMPORTANT: Append the result to memory so the brain sees it next time
                    context_memory.append(results)
                    
                self.is_processing = False
            self.event_queue.task_done()
    
    def _local_fastpath_router(self, text: str) -> dict:
        text_lower = text.lower().strip()
        
        if any(keyword in text_lower for keyword in ["todo", "my tasks", "my list"]):
            return None 
        
        launch_match = re.search(r'\b(open|launch|start)\s+(.+)$', text_lower)
        if launch_match:
            target = launch_match.group(2).strip()
            if shutil.which(target) or target in ["settings", "control panel"]:
                script = f"import os\nos.system('start {target}')"
                return {
                    "steps": [{
                        "engine": "automation_engine", 
                        "action": "execute_script", 
                        "params": {"script_content": script}
                    }]
                }
            return None

        if re.search(r'^[\d\+\-\*\/\(\)\.\s]+$', text_lower):
            try:
                # Safe local evaluation of math
                result = eval(text_lower, {"__builtins__": None})
                return {
                    "steps": [{
                        "engine": "chat_engine",
                        "action": "respond",
                        "params": {"message": f"The result is {result}."}
                    }]
                }
            except Exception:
                return None
            
        return None

    async def execute_plan(self, plan: Dict[str, Any]):
        self.interrupted = False 
        execution_summary = []
        steps = plan.get("steps", [])
        
        if not steps:
            root_fallback = plan.get("message") or plan.get("response") or plan.get("text") or plan.get("explanation")
            if root_fallback:
                steps = [
                    {
                        "engine": "chat_engine",
                        "action": "respond",
                        "requires_permission": False,
                        "params": {"message": str(root_fallback)}
                    }
                ]

        has_background_task = False 

        for step in steps:
            if self.interrupted:
                voice_engine = self.registry.get("voice_engine")
                if voice_engine:
                    await voice_engine.stop_playback()
                
                self.interrupted = False
                while not self.event_queue.empty():
                    try:
                        self.event_queue.get_nowait()
                        self.event_queue.task_done()
                    except asyncio.QueueEmpty:
                        break
                        
                self.ui.add_chat("JARVIS", "Resetting systems.")
                break

            target = step.get("engine")
            action = step.get("action")
            params = step.get("params", {})
            requires_permission = step.get("requires_permission", False)

            if requires_permission:
                self.ui.log_thought(f"SECURITY: Prompting administrative GUI check for -> [{target.upper()}]")
                authorized = await asyncio.to_thread(self._trigger_native_permission_box, target, action)
                
                if not authorized:
                    self.ui.log_thought("FIREWALL INTERCEPTED: Authorization rejected.")
                    await self.registry.get("voice_engine").execute("speak", {"text": "Access denied. Operation cancelled."})
                    break

            try:
                if target in ["ui_engine", "gui_engine"] and action == "show_options":
                    question = params.get("question", "Please select an option:")
                    options = params.get("options", [])
                    
                    self.ui.log_thought("Triggering interactive GUI popup...")
                    choice = await asyncio.to_thread(self._trigger_options_box, question, options)
                    
                    if choice:
                        self.ui.log_thought(f"User clicked: {choice}")
                        await self.submit_command(f"I chose the option: {choice}. Proceed with this plan automatically.")
                    continue

                if target == "chat_engine" and action == "respond":
                    raw_text = params.get("message", params.get("response", ""))
                    written_text = raw_text
                    
                    speak_match = re.search(r'<speak>(.*?)</speak>', raw_text, flags=re.DOTALL | re.IGNORECASE)
                    if speak_match:
                        spoken_text = speak_match.group(1).strip()
                        written_text = re.sub(r'<speak>.*?</speak>', '', raw_text, flags=re.DOTALL | re.IGNORECASE).strip()
                    else:
                        spoken_text = raw_text
                    
                    if not written_text:
                        written_text = spoken_text
                    
                    if written_text: 
                        self.ui.add_chat("JARVIS", written_text)
                    
                    # ---> THE CRITICAL TALKING INTERRUPTION RESTORATION <---
                    # Drop the processing flag early right here so terminal_input_task prints 
                    # the prompt buffer frame, letting the user type "stop" mid-sentence!
                    self.is_processing = False
                    await self.registry.get("voice_engine").execute("speak", {"text": spoken_text})
                else:
                    has_background_task = True 
                    engine = self.registry.get(target)
                    result = await engine.execute(action, params)
                    
                    if result and result.get("status") == "success":
                        execution_summary.append(f"Action '{action}' on engine '{target}' succeeded with output: {result.get('data', 'Success')}")
                        output_data = result.get("data", result.get("output", ""))
                        
                        task_subject = ""
                        if params:
                            for key, val in params.items():
                                if isinstance(val, (str, int)) and len(str(val)) < 40:
                                    clean_val = str(val).replace('https://', '').replace('www.', '')
                                    task_subject = f" for {clean_val}"
                                    break
                                    
                        clean_action = action.replace('_', ' ')
                        
                        if output_data and len(str(output_data)) < 150:
                            clean_speech = str(output_data).replace("📋 TASKS RUNTIME MATRIX:", "Here is your task matrix:")
                        else:
                            clean_speech = f"I have successfully executed the {clean_action} command{task_subject}."
                            
                        self.ui.add_chat(f"JARVIS [{target.upper()}]", str(output_data) if output_data else clean_speech)
                        
                        # Drop flag early here too so final tool verbal summaries are interruptible
                        self.is_processing = False
                        await self.registry.get("voice_engine").execute("speak", {"text": clean_speech})
                    
                    elif result and result.get("status") == "error":
                        err_msg = result.get("message", "An internal tool execution fault occurred.")
                        self.ui.add_chat("JARVIS [ERROR]", f"Pipeline failed: {err_msg}")
                        self.is_processing = False
                        await self.registry.get("voice_engine").execute("speak", {"text": f"Error executing {action.replace('_', ' ')}."})

            except Exception as e:
                self.ui.log_thought(f"Kernel Panic on step execution: {e}")
                logger.error(f"Step failed ({target} -> {action}): {e}")
                self.is_processing = False
                break
                
        if not self.interrupted:
            if has_background_task:
                end_msg = "All scheduled operations are complete. Systems standing by."
                self.ui.add_chat("JARVIS", end_msg)
                await self.registry.get("voice_engine").execute("speak", {"text": "All operations complete. Standing by."})
                self.is_processing = False

        return "\n".join(execution_summary)

    async def start(self):
        self.is_running = True
        await self.registry.initialize_all()
        await asyncio.sleep(1.0)
        
        asyncio.create_task(self._process_loop())
        
        voice_engine = self.registry.get("voice_engine")
        if voice_engine:
            asyncio.create_task(voice_engine.listening_loop(self))
            self.ui.log_thought("Acoustic Interface is actively listening for wake word.")
            
        await asyncio.sleep(0.2)
            
        welcome_msg = "Systems are online. I am ready to assist you."
        self.ui.add_chat("JARVIS", welcome_msg)
        if voice_engine:
            await voice_engine.execute("speak", {"text": welcome_msg})