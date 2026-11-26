import os
import io
import time
import base64
import logging
from typing import Optional, Dict, Any
from dotenv import load_dotenv
import httpx
from groq import Groq

load_dotenv()

logger = logging.getLogger("asr_service")

# ============================================================================
# API KEYS & CONFIGURATION
# Keys are read from environment variables (.env file).
# Placeholder fallbacks are provided if .env is missing.
# ============================================================================
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
HF_TOKEN = os.getenv("HF_TOKEN", "")

# Hugging Face ASR Inference API Model (e.g. openai/whisper-large-v3 or fine-tuned model)
HF_ASR_MODEL = os.getenv("HF_ASR_MODEL", "openai/whisper-large-v3")
HF_INFERENCE_URL = f"https://api-inference.huggingface.co/models/{HF_ASR_MODEL}"

# Initialize Groq client if key exists
_groq_client: Optional[Groq] = None

def get_groq_client() -> Optional[Groq]:
    global _groq_client
    api_key = os.getenv("GROQ_API_KEY", "")
    if not api_key or api_key == "your_groq_api_key_here":
        return None
    if _groq_client is None:
        _groq_client = Groq(api_key=api_key)
    return _groq_client


async def transcribe_with_groq(audio_bytes: bytes, filename: str = "audio.wav") -> Dict[str, Any]:
    """
    Ultra-low latency Speech-to-Text using Groq Whisper API (whisper-large-v3).
    Typically returns in < 300ms.
    """
    client = get_groq_client()
    if not client:
        raise ValueError("Groq API key not set or invalid in .env (GROQ_API_KEY)")

    start_time = time.perf_counter()
    # In-memory buffer passed to Groq audio translations/transcriptions
    audio_file = (filename, audio_bytes)
    
    # Run in threadpool to avoid blocking async loop
    import asyncio
    loop = asyncio.get_event_loop()
    transcription = await loop.run_in_executor(
        None,
        lambda: client.audio.transcriptions.create(
            file=audio_file,
            model="whisper-large-v3",
            language="en",
            response_format="verbose_json",
            temperature=0.0
        )
    )
    duration_ms = int((time.perf_counter() - start_time) * 1000)

    text = transcription.text.strip() if hasattr(transcription, "text") else str(transcription).strip()

    # Filter out empty noise, single dots, or hallucinated non-latin text
    if text in [".", "..", "...", "Thank you.", "Bye.", "Amara"]:
        text = ""
    # Filter if contains mostly non-ascii/bengali hallucinations during silence
    non_ascii_count = sum(1 for c in text if ord(c) > 127)
    if len(text) > 0 and (non_ascii_count / len(text)) > 0.4:
        text = ""

    return {
        "text": text,
        "provider": "groq",
        "model": "whisper-large-v3",
        "latency_ms": duration_ms
    }


async def transcribe_with_huggingface(audio_bytes: bytes) -> Dict[str, Any]:
    """
    Automatic Speech Recognition using Hugging Face Inference API.
    Uses the configured HF_TOKEN and HF_ASR_MODEL.
    """
    token = os.getenv("HF_TOKEN", "")
    if not token or token.startswith("your_"):
        raise ValueError("Hugging Face API token not set or invalid in .env (HF_TOKEN)")

    headers = {"Authorization": f"Bearer {token}"}
    start_time = time.perf_counter()

    async with httpx.AsyncClient(timeout=30.0) as http_client:
        response = await http_client.post(
            HF_INFERENCE_URL,
            headers=headers,
            content=audio_bytes
        )
        duration_ms = int((time.perf_counter() - start_time) * 1000)

        if response.status_code != 200:
            raise RuntimeError(f"Hugging Face ASR Error ({response.status_code}): {response.text}")

        result = response.json()
        # Hugging Face usually returns {"text": "transcribed speech"}
        if isinstance(result, dict) and "text" in result:
            transcription_text = result["text"].strip()
        elif isinstance(result, list) and len(result) > 0 and "text" in result[0]:
            transcription_text = result[0]["text"].strip()
        else:
            transcription_text = str(result)

        return {
            "text": transcription_text,
            "provider": "huggingface",
            "model": HF_ASR_MODEL,
            "latency_ms": duration_ms
        }


async def transcribe_audio(
    audio_bytes: bytes,
    preferred_provider: Optional[str] = None,
    filename: str = "audio.wav"
) -> Dict[str, Any]:
    """
    Transcribes audio with fallback:
    1. If preferred_provider is 'groq' (or default): try Groq Whisper (ultra-fast).
       If Groq is not configured or fails, fallback to Hugging Face ASR API.
    2. If preferred_provider is 'huggingface': try Hugging Face ASR API.
       If HF fails, fallback to Groq.
    3. If neither key is provided, returns informative mock text without crashing.
    """
    provider = (preferred_provider or os.getenv("ASR_PROVIDER", "groq")).lower()

    # Determine order
    if provider == "huggingface":
        providers_to_try = [transcribe_with_huggingface, transcribe_with_groq]
    else:
        providers_to_try = [transcribe_with_groq, transcribe_with_huggingface]

    errors = []
    for fn in providers_to_try:
        try:
            if fn == transcribe_with_groq:
                return await fn(audio_bytes, filename=filename)
            else:
                return await fn(audio_bytes)
        except Exception as e:
            errors.append(f"{fn.__name__}: {str(e)}")
            logger.warning(f"ASR attempt failed with {fn.__name__}: {e}")

    # Fallback simulation if keys are missing so developer UI does not break
    logger.error(f"All ASR providers failed: {errors}")
    return {
        "text": "(Audio received - Please add your GROQ_API_KEY or HF_TOKEN in .env to see real-time Whisper transcript)",
        "provider": "mock_fallback",
        "model": "none",
        "latency_ms": 10,
        "errors": errors
    }
