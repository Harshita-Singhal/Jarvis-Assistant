import asyncio
import os
import sys
import logging
from datetime import datetime

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# --- FALLBACK MECHANISM: Master Debug Logger ---
logging.basicConfig(
    level=logging.INFO, 
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('jarvis_debug.log'), # Save errors to the backup file
        logging.StreamHandler(sys.stdout)        # Print normal INFO logs to the terminal screen
    ]
)

from core.registry import EngineRegistry
from core.orchestrator import JarvisOrchestrator
from ui.terminal_ui import JarvisTerminalUI

# Senses
from senses.voice_engine import VoiceEngine
from senses.vision_engine import VisionEngine

# Hands
from hands.system_tools import SystemToolsEngine
from hands.task_manager import TaskManagerEngine
from hands.automation_engine import AutomationEngine
from hands.chat_engine import ChatEngine
from hands.workspace_provider import WorkspaceProvider

async def terminal_input_task(orchestrator):
    """Monitors standard keyboard entry streams safely without terminal graphical glitches or voice engine interruptions."""
    import msvcrt
    
    while not orchestrator.is_running:
        await asyncio.sleep(0.5)
    
    # Secure buffer window allowing the acoustic interfaces to mount and greet completely
    await asyncio.sleep(2.5) 
    
    while True:
        # 1. COOPERATIVE WAIT: Stay silent while the orchestrator is speaking or executing plans
        while orchestrator.is_processing or not orchestrator.event_queue.empty():
            await asyncio.sleep(0.2)
        
        # 2. STABILIZATION WINDOW: Let background system logs print and settle comfortably
        await asyncio.sleep(0.6)
        
        if orchestrator.is_processing or not orchestrator.event_queue.empty():
            continue
            
        current_time = datetime.now().strftime("%H:%M:%S")
        
        # 3. MAIN-THREAD SYNCHRONIZED WRITE: This stops the cross-thread collision!
        sys.stdout.write(f"\n[{current_time}] USER Prompt > ")
        sys.stdout.flush()
        
        # 4. NON-BLOCKING POLLING GATE: Wait for a physical keypress without locking the async loop
        has_key = False
        while not orchestrator.is_processing and orchestrator.event_queue.empty():
            if msvcrt.kbhit():
                has_key = True
                break
            await asyncio.sleep(0.05)
        
        if not has_key:
            continue
        
        # 5. ISOLATED INPUT HOOK & FALLBACK WRAPPER
        try:
            user_text = await asyncio.to_thread(input) 
        except Exception as e:
            # PLAN B: Log the error to the file and continue without crashing the terminal loop
            logging.error(f"[FALLBACK TRIGGERED] Terminal input stream failed: {e}")
            continue
        
        # === SURGICAL INTERACTION GATE ===
        if orchestrator.is_processing or not orchestrator.event_queue.empty():
            continue
        
        if user_text:
            user_text_stripped = user_text.strip()
            if user_text_stripped.lower() in ["exit", "quit", "shutdown"]: 
                os._exit(0)
            await orchestrator.submit_command(user_text_stripped)
            
        await asyncio.sleep(0.05)

async def main():
    print("--- STARTING JARVIS KERNEL ---")
    
    ui = JarvisTerminalUI()
    registry = EngineRegistry()
    
    # --- ISOLATED ENGINE FALLBACK LOOP ---
    # By loading these one by one, if one crashes, the rest will still start!
    engine_classes = [
        VoiceEngine,
        VisionEngine,
        SystemToolsEngine,
        TaskManagerEngine,
        AutomationEngine,
        ChatEngine,
        WorkspaceProvider
    ]
    
    for engine_class in engine_classes:
        try:
            engine_instance = engine_class()
            registry.register(engine_instance)
        except Exception as e:
            engine_name = engine_class.__name__
            logging.error(f"[FALLBACK TRIGGERED] Failed to initialize {engine_name}: {e}")
            print(f"System Alert: {engine_name} failed to load. Jarvis will operate with reduced capabilities.")
    
    orchestrator = JarvisOrchestrator(registry, ui)
    ui.log_thought("Kernel initialization complete. Systems standing by.")

    try:
        await asyncio.gather(
            orchestrator.start(),
            ui.run(),
            terminal_input_task(orchestrator)
        )
    except KeyboardInterrupt:
        ui.log_thought("System shutdown initiated by user interrupt request.")
    except Exception as e:
        # MASTER KERNEL FALLBACK: Catch fatal crashes, log them, and keep system from hard-crashing
        logging.error(f"[FALLBACK TRIGGERED] Critical Kernel Panic: {e}")
        ui.log_thought(f"Kernel Panic: A critical fault was intercepted and logged to jarvis_debug.log.")
    finally:
        print("--- KERNEL SHUTDOWN ---")

if __name__ == "__main__":
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())