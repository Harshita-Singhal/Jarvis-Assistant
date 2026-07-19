import asyncio
import io
import wave
import httpx
import sounddevice as sd
import numpy as np
import edge_tts
import queue
import logging
import pygame
import re
import sys
import time
from openwakeword.model import Model as OWWModel
from core.base_engine import BaseEngine
from core.config import config
from typing import Dict, Any

logger = logging.getLogger("VoiceEngine")

class VoiceEngine(BaseEngine):
    def __init__(self):
        self.is_listening = False
        self.audio_queue = queue.Queue()
        self.voice_id = "en-US-ChristopherNeural"
        self.oww_model = None
        self.orchestrator = None
        self.is_generating_or_speaking = False
        self.active_mode_expiry = 0.0  
        self.voice_interaction_active = False
        pygame.mixer.init(frequency=24000)

    @property
    def name(self) -> str: 
        return "voice_engine"

    async def initialize(self) -> None:
        logger.info("Loading OpenWakeWord ONNX acoustic structures...")
        try:
            self.oww_model = OWWModel(
                wakeword_models=["hey_jarvis"], 
                inference_framework="onnx"
            )
            logger.info("Acoustic Interface model arrays successfully mounted to RAM.")
        except Exception as e:
            logger.error(f"Failed to initialize Acoustic Interface models: {e}")
            self.oww_model = None

    def _audio_callback(self, indata, frames, time_info, status):
        if status:
            logger.debug(f"Audio Stream Warning: {status}")
        self.audio_queue.put(indata.copy())

    async def _download_sentence(self, sentence: str) -> bytes:
        try:
            communicate = edge_tts.Communicate(sentence, self.voice_id)
            audio_data = b""
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    audio_data += chunk["data"]
            return audio_data
        except Exception as e:
            logger.error(f"Failed fetching sentence block from cloud TTS: {e}")
            return b""

    async def execute(self, action: str, params: Dict[str, Any]) -> Dict[str, Any]:
        if action == "stop":
            await self.stop_playback()
            return {"status": "success"}

        if action == "speak":
            text = params.get("text", "")
            if text:
                try:
                    await self.stop_playback()
                    self.is_generating_or_speaking = True 
                    
                    sentences = [s.strip() for s in re.split(r'(?<=[.!?]) +', text) if s.strip()]
                    download_tasks = [asyncio.create_task(self._download_sentence(s)) for s in sentences]
                    
                    for task in download_tasks:
                        if self.orchestrator and self.orchestrator.interrupted:
                            # FIX 2: Prevent memory leaks by killing pending background downloads!
                            for t in download_tasks:
                                if not t.done():
                                    t.cancel()
                            break
                            
                        audio_data = await task 
                        
                        if not audio_data:
                            continue
                            
                        audio_stream = io.BytesIO(audio_data)
                        pygame.mixer.music.load(audio_stream, "mp3")
                        pygame.mixer.music.play()
                        
                        while pygame.mixer.music.get_busy():
                            if self.orchestrator and self.orchestrator.interrupted:
                                for t in download_tasks:
                                    if not t.done():
                                        t.cancel()
                                await self.stop_playback()
                                return {"status": "success"}
                            await asyncio.sleep(0.02)
                        
                except Exception as e:
                    logger.error(f"In-memory TTS stream generation failed: {e}")
                    return {"status": "error"}
                finally:
                    self.is_generating_or_speaking = False 
                    if self.orchestrator and self.orchestrator.interrupted:
                        self.active_mode_expiry = 0.0
                        self.voice_interaction_active = False
                    elif self.voice_interaction_active:
                        self.active_mode_expiry = time.time() + 5.0 
                    else:
                        self.active_mode_expiry = 0.0 
                    
            return {"status": "success"}
        return {"status": "error", "message": "Unknown voice engine directive."}
    
    async def stop_playback(self):
        try:
            if pygame.mixer.music.get_busy():
                pygame.mixer.music.stop()
                logger.info("Pygame audio stream killed by orchestrator directive.")
            with self.audio_queue.mutex:
                self.audio_queue.queue.clear()
        except Exception as e:
            logger.error(f"Failed to clear audio stream buffers: {e}")

    async def _transcribe_cloud(self, audio_data: np.ndarray, samplerate: int) -> str:
        if len(audio_data) < 8000: 
            return ""
    
        wav_io = io.BytesIO()
        with wave.open(wav_io, 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(samplerate)
            wf.writeframes(audio_data.tobytes())
        
        wav_io.seek(0)
        url = f"{config.BRAIN_BASE_URL}/audio/transcriptions"
        headers = {"Authorization": f"Bearer {config.GROQ_API_KEY}"}
        
        async with httpx.AsyncClient() as client:
            try:
                res = await client.post(
                    url, 
                    headers=headers, 
                    files={"file": ("audio.wav", wav_io, "audio/wav")}, 
                    data={"model": config.STT_MODEL, "language": "en"}
                )
                res.raise_for_status()
                return res.json().get("text", "").strip()
            except Exception as e:
                logger.error(f"Cloud STT Gateway Exception: {e}")
                return ""

    async def handle_transcription(self, audio, samplerate, orchestrator):
        transcription = await self._transcribe_cloud(audio, samplerate)
        
        if transcription:
            transcription = transcription.strip()
            # ADVANCED DEDUPLICATION: Catches STT echoes logically regardless of punctuation
            length = len(transcription)
            if length > 10:
                halfway = length // 2
                part1 = transcription[:halfway].strip()
                part2 = transcription[halfway:].strip()
                
                # Compare the two halves ignoring punctuation and case
                clean1 = re.sub(r'[^\w\s]', '', part1).lower()
                clean2 = re.sub(r'[^\w\s]', '', part2).lower()
                
                if clean1 == clean2 and len(clean1) > 0:
                    transcription = part1 # Keep only the first half

        if transcription and transcription.strip():
            await orchestrator.submit_command(transcription)
        else:
            self.active_mode_expiry = 0.0
            self.voice_interaction_active = False

    async def listening_loop(self, orchestrator):
        self.orchestrator = orchestrator
        if self.oww_model is None:
            logger.error("Acoustic interface models missing. Background listener aborted.")
            return

        self.is_listening = True
        samplerate = 16000
        blocksize = 1280 
        
        stream = sd.InputStream(
            samplerate=samplerate, 
            blocksize=blocksize, 
            dtype='int16', 
            channels=1, 
            callback=self._audio_callback
        )
        
        with stream:
            wake_word_key = "hey_jarvis"
            
            while self.is_listening:
                if self.audio_queue.qsize() > 50:
                    with self.audio_queue.mutex:
                        self.audio_queue.queue.clear()

                try:
                    chunk = self.audio_queue.get_nowait()
                except queue.Empty:
                    await asyncio.sleep(0.01)
                    continue

                audio_array = chunk.flatten()
                prediction = self.oww_model.predict(audio_array)

                if self.is_generating_or_speaking or pygame.mixer.music.get_busy():
                    if prediction.get(wake_word_key, 0) > 0.20:  
                        self.orchestrator.interrupted = True
                        await self.stop_playback()
                        self.is_generating_or_speaking = False
                        self.active_mode_expiry = 0.0  
                        self.voice_interaction_active = False
                        print("\n")
                        self.orchestrator.ui.add_chat("JARVIS", "[Interrupted] Standing down.")
                        with self.audio_queue.mutex:
                            self.audio_queue.queue.clear()
                    continue  

                is_active = time.time() < self.active_mode_expiry
                
                if not is_active:
                    self.voice_interaction_active = False
                
                vol = np.abs(audio_array.astype(float)).mean()

                wake_word_triggered = prediction.get(wake_word_key, 0) > 0.15
                follow_up_triggered = is_active and vol > 3000 

                if wake_word_triggered or follow_up_triggered:
                    
                    # FIX 3: Native ANSI escape code to surgically erase the ghost prompt
                    sys.stdout.write("\r\033[K")
                    sys.stdout.flush()
                    
                    if wake_word_triggered:
                        self.voice_interaction_active = True 
                        orchestrator.ui.log_thought("Wake word detected! Listening for command...")
                    else:
                        orchestrator.ui.log_thought("Continuous flow active! Listening for follow-up...")
                    
                    # FIX 1: Let the microphone "settle" for 0.3s BEFORE clearing the queue to prevent echo bleeds
                    # FIX 1: Let the microphone "settle" for 0.3s BEFORE clearing the queue[cite: 9]
                    await asyncio.sleep(0.3)
                    
                    # DYNAMIC CALIBRATION: Sample the last few chunks to establish the current room noise floor
                    ambient_samples = []
                    while not self.audio_queue.empty():
                        ambient_samples.append(np.abs(self.audio_queue.get_nowait().flatten()).mean())
                    
                    # Set the speech threshold slightly above the ambient noise room floor (minimum 400)
                    room_noise_floor = np.mean(ambient_samples) if ambient_samples else 300
                    speech_threshold = max(room_noise_floor * 1.5, 400.0)
                    
                    cmd_chunks = []
                    silence_blocks = 0
                    empty_blocks = 0 
                    
                    # SPEED UP: Lower max_silence from 15 to 6 blocks (~0.5 seconds of silence to trigger cut-off)
                    max_silence = 6  
                    max_duration = 375 
                    has_spoken = follow_up_triggered
                    chunks_recorded = 0
                    
                    while len(cmd_chunks) < max_duration:
                        try:
                            rec_chunk = self.audio_queue.get_nowait()
                        except queue.Empty:
                            await asyncio.sleep(0.01)
                            continue
                            
                        cmd_chunks.append(rec_chunk)
                        chunks_recorded += 1
                        flat_rec = rec_chunk.flatten()
                        
                        stop_prediction = self.oww_model.predict(flat_rec)
                        
                        if chunks_recorded > 15:
                            if stop_prediction.get(wake_word_key, 0) > 0.15:
                                orchestrator.ui.log_thought("Recording loop aborted by manual override.")
                                cmd_chunks = []
                                break
                        
                        volume = np.abs(flat_rec).mean()
                        
                        # Use the dynamically calibrated threshold instead of a hardcoded value
                        if volume > speech_threshold:  
                            has_spoken = True
                            silence_blocks = 0
                            empty_blocks = 0
                        elif has_spoken:
                            silence_blocks += 1
                        else:
                            empty_blocks += 1
                            
                        if has_spoken and silence_blocks >= max_silence:
                            orchestrator.ui.log_thought("Silence detected. Transcribing...")
                            break
                            
                        if not has_spoken and empty_blocks >= 35:
                            orchestrator.ui.log_thought("No command audio detected. Resetting interface.")
                            cmd_chunks = []
                            break
                        
                    if cmd_chunks:
                        cmd_audio = np.concatenate(cmd_chunks, axis=0).flatten()
                        self.active_mode_expiry = 0.0
                        asyncio.create_task(self.handle_transcription(cmd_audio, samplerate, orchestrator))
                
                await asyncio.sleep(0.001)