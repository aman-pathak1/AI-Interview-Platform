import os
import time
import logging
import asyncio
from typing import Dict, Any, List

import httpx
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger("ser_service")

# ============================================================================
# Speech Emotion Recognition (SER) Service
# Uses Hugging Face Inference API with multiple model fallbacks.
# Primary model: superb/wav2vec2-large-superb-er
# ============================================================================

SER_MODELS = [
    "superb/wav2vec2-large-superb-er",
    "ehcalabres/wav2vec2-lg-xlsr-en-speech-emotion-recognition",
]

# Hugging Face's current router endpoint for the hf-inference provider.
HF_INFERENCE_URL = "https://router.huggingface.co/hf-inference/models/{model_id}"

# Retry a model while Hugging Face is loading it (HTTP 503).
MODEL_LOADING_RETRIES = 2
MODEL_LOADING_RETRY_DELAY = 2.0

# Map raw HF model labels -> friendly display names.
EMOTION_LABELS_MAP: Dict[str, str] = {
    # superb/wav2vec2-large-superb-er
    "neu": "Neutral",
    "hap": "Happy",
    "sad": "Sad",
    "ang": "Angry",
    "fear": "Fearful",
    "dis": "Disgusted",
    "sur": "Surprised",
    # ehcalabres model
    "neutral": "Neutral",
    "happy": "Happy",
    "sad": "Sad",
    "angry": "Angry",
    "fearful": "Fearful",
    "disgusted": "Disgusted",
    "surprised": "Surprised",
    "calm": "Calm",
}

# Colour coding for each emotion (used by the frontend).
EMOTION_COLORS: Dict[str, str] = {
    "Neutral": "#6b7280",
    "Calm": "#10b981",
    "Happy": "#f59e0b",
    "Sad": "#3b82f6",
    "Angry": "#ef4444",
    "Fearful": "#8b5cf6",
    "Disgusted": "#ec4899",
    "Surprised": "#06b6d4",
}

# Interview-specific insight text for each emotion.
INTERVIEW_INSIGHTS: Dict[str, str] = {
    "Neutral": "Calm and composed — excellent for professional interviews.",
    "Calm": "Relaxed and steady — projects confidence under pressure.",
    "Happy": "Positive and enthusiastic — great energy for the interview.",
    "Sad": "Voice suggests low energy — maintain enthusiasm and engagement.",
    "Angry": "Slight tension detected — take a breath and stay composed.",
    "Fearful": "Some nervousness detected — normal in interviews; breathe steadily.",
    "Disgusted": "Slight discomfort detected — stay engaged and positive.",
    "Surprised": "Surprise noted — take a moment to collect your thoughts.",
}


async def analyze_emotion(
    audio_bytes: bytes,
    filename: str = "audio.wav",
) -> Dict[str, Any]:
    """
    Analyse speech emotion via the Hugging Face Inference API.

    Returns:
        {
            "dominant_emotion": str,
            "confidence": float,          # 0-100
            "scores": [{"emotion": str, "score": float}],
            "color": str,
            "insight": str,
            "model": str,
            "latency_ms": int,
            "status": "success" | "mock"
        }
    """
    if not audio_bytes:
        logger.warning("SER received empty audio — returning mock result")
        return _mock_result()

    token = os.getenv("HF_TOKEN", "").strip()
    if not token or token.lower().startswith("your_"):
        logger.warning("HF_TOKEN not configured — returning mock SER result")
        return _mock_result()

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/octet-stream",
    }

    # Reuse one AsyncClient for the model attempts in this request.
    timeout = httpx.Timeout(90.0, connect=20.0)

    async with httpx.AsyncClient(timeout=timeout, headers=headers) as client:
        for model_id in SER_MODELS:
            url = HF_INFERENCE_URL.format(model_id=model_id)
            attempt = 0

            while attempt <= MODEL_LOADING_RETRIES:
                start = time.perf_counter()

                try:
                    response = await client.post(url, content=audio_bytes)
                    latency_ms = int((time.perf_counter() - start) * 1000)

                    if response.status_code == 503:
                        attempt += 1
                        if attempt <= MODEL_LOADING_RETRIES:
                            logger.warning(
                                "SER model %s is loading (503). Retry %s/%s.",
                                model_id,
                                attempt,
                                MODEL_LOADING_RETRIES,
                            )
                            await asyncio.sleep(MODEL_LOADING_RETRY_DELAY * attempt)
                            continue

                        logger.warning(
                            "SER model %s remained unavailable after retries: %s",
                            model_id,
                            response.text[:300],
                        )
                        break

                    if response.status_code == 429:
                        logger.warning(
                            "SER model %s rate limited (429): %s",
                            model_id,
                            response.text[:300],
                        )
                        break

                    if response.status_code != 200:
                        logger.warning(
                            "SER model %s returned HTTP %s: %s",
                            model_id,
                            response.status_code,
                            response.text[:300],
                        )
                        break

                    try:
                        raw = response.json()
                    except ValueError:
                        logger.warning(
                            "SER model %s returned non-JSON response: %s",
                            model_id,
                            response.text[:300],
                        )
                        break

                    parsed = _parse_hf_result(raw, model_id, latency_ms)
                    if parsed:
                        return parsed

                    break

                except (httpx.TimeoutException, httpx.ConnectError, httpx.RequestError) as exc:
                    logger.warning(
                        "SER request failed for model %s: %s",
                        model_id,
                        exc,
                    )
                    break
                except Exception:
                    logger.exception("Unexpected SER error for model %s", model_id)
                    break

    logger.error("All SER models failed — returning mock result")
    return _mock_result()


def _parse_hf_result(
    raw: Any,
    model_id: str,
    latency_ms: int,
) -> Dict[str, Any] | None:
    """Parse Hugging Face audio-classification output."""
    items = []

    if isinstance(raw, list):
        # Output may be [[{...}]] or [{...}].
        inner = raw[0] if raw and isinstance(raw[0], list) else raw

        for item in inner:
            if isinstance(item, dict) and "label" in item and "score" in item:
                raw_label = str(item["label"]).lower().strip()
                friendly = EMOTION_LABELS_MAP.get(raw_label, raw_label.capitalize())

                try:
                    score = float(item["score"])
                except (TypeError, ValueError):
                    continue

                items.append({
                    "emotion": friendly,
                    "score": round(score, 4),
                })

    if not items:
        logger.warning(
            "SER model %s: unexpected response format: %s",
            model_id,
            str(raw)[:300],
        )
        return None

    items.sort(key=lambda item: item["score"], reverse=True)

    dominant = items[0]["emotion"]
    confidence = round(items[0]["score"] * 100, 1)

    return {
        "dominant_emotion": dominant,
        "confidence": confidence,
        "scores": items[:5],
        "color": EMOTION_COLORS.get(dominant, "#6b7280"),
        "insight": INTERVIEW_INSIGHTS.get(
            dominant,
            "Emotion analysed successfully.",
        ),
        "model": model_id,
        "latency_ms": latency_ms,
        "status": "success",
    }


def _mock_result() -> Dict[str, Any]:
    return {
        "dominant_emotion": "Neutral",
        "confidence": 72.5,
        "scores": [
            {"emotion": "Neutral", "score": 0.725},
            {"emotion": "Calm", "score": 0.145},
            {"emotion": "Happy", "score": 0.085},
            {"emotion": "Sad", "score": 0.030},
            {"emotion": "Angry", "score": 0.015},
        ],
        "color": "#6b7280",
        "insight": "Calm and composed — excellent for professional interviews.",
        "model": "mock_fallback",
        "latency_ms": 5,
        "status": "mock",
    }


def aggregate_emotion_data(emotion_map: Dict[str, Dict]) -> Dict[str, Any]:
    """
    Given a dict of {question_number_str: ser_result},
    build an aggregated summary for the report.
    """
    if not emotion_map:
        return {}

    timeline = []
    emotion_counts: Dict[str, float] = {}

    for q_num_str, result in sorted(
        emotion_map.items(),
        key=lambda item: int(item[0]),
    ):
        dominant = result.get("dominant_emotion", "Neutral")
        confidence = result.get("confidence", 0.0)

        timeline.append({
            "questionNumber": int(q_num_str),
            "emotion": dominant,
            "confidence": confidence,
            "color": result.get(
                "color",
                EMOTION_COLORS.get(dominant, "#6b7280"),
            ),
            "insight": result.get("insight", ""),
            "scores": result.get("scores", []),
        })

        emotion_counts[dominant] = emotion_counts.get(dominant, 0) + 1

    total = sum(emotion_counts.values()) or 1

    breakdown = sorted(
        [
            {
                "emotion": emotion,
                "count": count,
                "percentage": round(count / total * 100, 1),
                "color": EMOTION_COLORS.get(emotion, "#6b7280"),
            }
            for emotion, count in emotion_counts.items()
        ],
        key=lambda item: item["percentage"],
        reverse=True,
    )

    dominant_overall = breakdown[0]["emotion"] if breakdown else "Neutral"
    overall_insight = INTERVIEW_INSIGHTS.get(dominant_overall, "")

    return {
        "dominantEmotionOverall": dominant_overall,
        "dominantColor": EMOTION_COLORS.get(dominant_overall, "#6b7280"),
        "emotionTimeline": timeline,
        "emotionBreakdown": breakdown,
        "overallInsight": overall_insight,
    }
