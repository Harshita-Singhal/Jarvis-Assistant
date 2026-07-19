import base64
import os
import io
import mss
import httpx
import asyncio
import random
import logging
from PIL import Image
from core.base_engine import BaseEngine
from core.config import config
from typing import Dict, Any

logger = logging.getLogger("VisionEngine")

class VisionEngine(BaseEngine):
    def __init__(self, target_width=768):
        self.target_width = target_width

    @property
    def name(self) -> str: return "vision_engine"
    
    async def initialize(self) -> None:
        self.sandbox_dir = os.path.join(os.getcwd(), "sandbox")
        os.makedirs(self.sandbox_dir, exist_ok=True)

    def _process_and_encode_image(self, img: Image.Image) -> str:
        if img.mode != "RGB": img = img.convert("RGB")
        if img.width > self.target_width:
            w_percent = (self.target_width / float(img.width))
            h_size = int((float(img.height) * float(w_percent)))
            img = img.resize((self.target_width, h_size), Image.Resampling.LANCZOS)
        buffered = io.BytesIO()
        img.save(buffered, format="JPEG", quality=85)
        return base64.b64encode(buffered.getvalue()).decode("utf-8")

    async def _analyze_with_vision_model(self, base64_image: str, prompt: str) -> Dict[str, Any]:
        """
        Robust analysis with retry logic synchronized with your LLM client.
        """
        url = f"{config.BRAIN_BASE_URL}/chat/completions"
        headers = {
            "Authorization": f"Bearer {config.GROQ_API_KEY}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": "meta-llama/llama-4-scout-17b-16e-instruct",
            "messages": [
                {"role": "user", "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"}}
                ]}
            ],
            "temperature": 0.4
        }
        
        max_retries = 5
        base_delay = 2.0
        
        for attempt in range(max_retries):
            try:
                async with httpx.AsyncClient(timeout=30.0) as client:
                    response = await client.post(url, headers=headers, json=payload)
                    
                    if response.status_code == 429:
                        if attempt == max_retries - 1:
                            return {"status": "error", "message": "Max rate limit retries reached."}
                        
                        delay = min(base_delay * (2 ** attempt), 60.0)
                        jitter = random.uniform(0, delay * 0.1)
                        await asyncio.sleep(delay + jitter)
                        continue
                    
                    response.raise_for_status()
                    content = response.json()["choices"][0]["message"]["content"]
                    return {"status": "success", "data": content}
                
            except httpx.HTTPStatusError as e:
                logger.error(f"Vision API HTTP Error {e.response.status_code}: {e.response.text}")
                return {"status": "error", "message": f"HTTP {e.response.status_code}: {e.response.text}"}
            except Exception as e:
                logger.error(f"Vision API Exception: {e}")
                if attempt == max_retries - 1:
                    return {"status": "error", "message": str(e)}
                await asyncio.sleep(base_delay * (2 ** attempt))
                    
        return {"status": "error", "message": "Unknown error in vision engine."}

    async def execute(self, action: str, params: Dict[str, Any]) -> Dict[str, Any]:
        user_prompt = params.get("prompt", "Analyze this image and describe its contents.")
        
        try:
            if action == "capture_and_analyze":
                with mss.mss() as sct:
                    monitor = sct.monitors[1]
                    sct_img = sct.grab(monitor)
                    img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
                    b64 = self._process_and_encode_image(img)
                return await self._analyze_with_vision_model(b64, user_prompt)
            
            elif action == "analyze_local":
                filepath = params.get("filepath", "")
                if not os.path.exists(filepath):
                    return await self.execute("capture_and_analyze", params)
                with Image.open(filepath) as img:
                    b64 = self._process_and_encode_image(img)
                return await self._analyze_with_vision_model(b64, user_prompt)
                    
            elif action == "analyze_internet":
                url = params.get("url", "")
                async with httpx.AsyncClient(timeout=10.0) as client:
                    response = await client.get(url)
                    response.raise_for_status()
                    with Image.open(io.BytesIO(response.content)) as img:
                        b64 = self._process_and_encode_image(img)
                return await self._analyze_with_vision_model(b64, user_prompt)
                        
        except Exception as e:
            return {"status": "error", "message": str(e)}
            
        return {"status": "error", "message": f"Unknown action: {action}"}