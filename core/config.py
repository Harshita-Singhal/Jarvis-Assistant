import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict
from dotenv import load_dotenv

load_dotenv()

class Settings(BaseSettings):
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    BRAIN_BASE_URL: str = "https://api.groq.com/openai/v1"
    
    BRAIN_MODEL: str = "llama-3.3-70b-versatile" 
    STT_MODEL: str = "whisper-large-v3"
    
    BASE_DIR: Path = Path(__file__).resolve().parent.parent

    model_config = SettingsConfigDict(extra="ignore")

config = Settings()