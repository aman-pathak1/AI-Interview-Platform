import os
import asyncio

import json

import uuid

import shutil

import base64

import logging

import re

from datetime import datetime

from pathlib import Path

from typing import Dict, Any, Optional



from dotenv import load_dotenv

from fastapi import (

    FastAPI,

    File,

    HTTPException,

    UploadFile,

    WebSocket,

    WebSocketDisconnect,

    Query,

)

from fastapi.middleware.cors import CORSMiddleware

from pydantic import BaseModel

from pypdf import PdfReader

from docx import Document



# LangChain / Chroma are imported lazily inside create_vector_database()

# so the API can start even if optional RAG dependencies fail.



from services.asr_service import (

    transcribe_audio,

    transcribe_with_groq,

    transcribe_with_huggingface,

)

from services.ser_service import analyze_emotion, aggregate_emotion_data



load_dotenv()



logging.basicConfig(level=logging.INFO)

logger = logging.getLogger("ai_interview")


def analyze_face_frame(image_base64: str) -> Dict[str, Any]:
    """
    Analyze one webcam frame with DeepFace.

    Uses confidence/size filtering and duplicate-box suppression to reduce
    false multiple-face warnings. Head direction is an approximate estimate.
    """
    try:
        import cv2
        import numpy as np
        from deepface import DeepFace

        if not image_base64:
            return {
                "status": "no_frame",
                "direction": "unknown",
                "message": "No camera frame received.",
            }

        if "," in image_base64:
            image_base64 = image_base64.split(",", 1)[1]

        image_bytes = base64.b64decode(image_base64, validate=True)
        image_array = np.frombuffer(image_bytes, dtype=np.uint8)
        frame = cv2.imdecode(image_array, cv2.IMREAD_COLOR)

        if frame is None:
            return {
                "status": "invalid_frame",
                "direction": "unknown",
                "message": "Could not read the camera frame.",
            }

        frame_height, frame_width = frame.shape[:2]
        frame_area = float(frame_width * frame_height)

        faces = DeepFace.extract_faces(
            img_path=frame,
            detector_backend="retinaface",
            enforce_detection=False,
            align=False,
        )

        # Reject weak detections and tiny background artifacts.
        candidates = []
        for item in (faces or []):
            area = item.get("facial_area") or {}
            try:
                confidence = float(item.get("confidence", 0.0) or 0.0)
                x = max(0, int(area.get("x", 0)))
                y = max(0, int(area.get("y", 0)))
                w = max(0, int(area.get("w", 0)))
                h = max(0, int(area.get("h", 0)))
            except (TypeError, ValueError):
                continue

            if w <= 0 or h <= 0:
                continue
            if confidence < 0.65:
                continue
            if (w * h) / frame_area < 0.025:
                continue

            # Clip boxes to the actual frame.
            x2 = min(frame_width, x + w)
            y2 = min(frame_height, y + h)
            x = min(frame_width, x)
            y = min(frame_height, y)
            w = x2 - x
            h = y2 - y
            if w <= 0 or h <= 0:
                continue

            candidates.append({
                "item": item,
                "confidence": confidence,
                "box": (x, y, w, h),
            })

        # Suppress duplicate/overlapping detections for the same person.
        candidates.sort(key=lambda entry: entry["confidence"], reverse=True)
        detected_faces = []

        def box_iou(box_a, box_b):
            ax, ay, aw, ah = box_a
            bx, by, bw, bh = box_b
            left = max(ax, bx)
            top = max(ay, by)
            right = min(ax + aw, bx + bw)
            bottom = min(ay + ah, by + bh)
            intersection = max(0, right - left) * max(0, bottom - top)
            union = (aw * ah) + (bw * bh) - intersection
            return intersection / union if union > 0 else 0.0

        accepted_boxes = []
        for candidate in candidates:
            if any(box_iou(candidate["box"], existing) >= 0.45
                   for existing in accepted_boxes):
                continue
            accepted_boxes.append(candidate["box"])
            detected_faces.append(candidate["item"])

        if not detected_faces:
            return {
                "status": "no_face",
                "face_count": 0,
                "direction": "unknown",
                "message": "Face not visible. Please face the camera.",
            }

        if len(detected_faces) > 1:
            return {
                "status": "multiple_faces",
                "face_count": len(detected_faces),
                "direction": "unknown",
                "message": "Multiple faces detected. Only the candidate should be visible.",
            }

        face = detected_faces[0]
        area = face.get("facial_area") or {}
        landmarks = area.get("landmarks") or area

        left_eye = landmarks.get("left_eye")
        right_eye = landmarks.get("right_eye")
        nose = landmarks.get("nose")

        if not (left_eye and right_eye and nose):
            return {
                "status": "face_detected",
                "face_count": 1,
                "direction": "unknown",
                "message": "Face detected. Head direction could not be estimated.",
            }

        try:
            eye_mid_x = (float(left_eye[0]) + float(right_eye[0])) / 2.0
            eye_mid_y = (float(left_eye[1]) + float(right_eye[1])) / 2.0
            nose_x = float(nose[0])
            nose_y = float(nose[1])
            face_width = max(float(area.get("w", 1)), 1.0)
            face_height = max(float(area.get("h", 1)), 1.0)
        except (TypeError, ValueError, IndexError):
            return {
                "status": "face_detected",
                "face_count": 1,
                "direction": "unknown",
                "message": "Face detected. Head direction could not be estimated.",
            }

        horizontal_offset = (nose_x - eye_mid_x) / face_width
        vertical_offset = (nose_y - eye_mid_y) / face_height

        # Wider neutral zone prevents small natural landmark shifts from
        # triggering warnings when the candidate is looking at the camera.
        if horizontal_offset < -0.18:
            direction = "looking_left"
        elif horizontal_offset > 0.18:
            direction = "looking_right"
        elif vertical_offset < 0.18:
            direction = "looking_up"
        elif vertical_offset > 0.42:
            direction = "looking_down"
        else:
            direction = "center"

        messages = {
            "looking_left": "Please look toward the camera.",
            "looking_right": "Please look toward the camera.",
            "looking_up": "Please keep your face toward the camera.",
            "looking_down": "Please look toward the camera.",
            "center": "Face centered.",
        }

        return {
            "status": "face_detected",
            "face_count": 1,
            "direction": direction,
            "message": messages[direction],
        }

    except Exception as error:
        logger.warning("DeepFace frame analysis failed: %s", error)
        return {
            "status": "analysis_error",
            "face_count": 0,
            "direction": "unknown",
            "message": "Face monitoring is temporarily unavailable.",
        }


HF_TOKEN = os.getenv("HF_TOKEN")

GROQ_CHAT_MODEL = os.getenv("GROQ_CHAT_MODEL", "llama-3.1-8b-instant")



UPLOAD_DIR = Path("uploads")

CHROMA_DIR = Path("data/chroma")

STATE_DIR = Path("data")

SESSIONS_FILE = STATE_DIR / "sessions.json"

RESUMES_FILE = STATE_DIR / "resumes.json"



UPLOAD_DIR.mkdir(exist_ok=True)

CHROMA_DIR.parent.mkdir(exist_ok=True)

STATE_DIR.mkdir(exist_ok=True)



app = FastAPI(title="AI Interview System")



app.add_middleware(

    CORSMiddleware,

    allow_origins=["*"],

    allow_credentials=True,

    allow_methods=["*"],

    allow_headers=["*"],

)



sessions_store: Dict[str, Dict[str, Any]] = {}

resumes_store: Dict[str, Dict[str, Any]] = {}





def _json_safe_resume(entry: Dict[str, Any]) -> Dict[str, Any]:

    return {

        "id": entry.get("id"),

        "filename": entry.get("filename"),

        "path": str(entry.get("path", "")),

        "text": entry.get("text", ""),

    }





def persist_state() -> None:

    try:

        with open(SESSIONS_FILE, "w", encoding="utf-8") as f:

            json.dump(sessions_store, f, default=str)

        with open(RESUMES_FILE, "w", encoding="utf-8") as f:

            json.dump(

                {k: _json_safe_resume(v) for k, v in resumes_store.items()},

                f,

            )

    except Exception as e:

        logger.warning("Failed to persist state: %s", e)





def load_state() -> None:

    global sessions_store, resumes_store

    try:

        if SESSIONS_FILE.exists():

            with open(SESSIONS_FILE, "r", encoding="utf-8") as f:

                sessions_store = json.load(f)



        if RESUMES_FILE.exists():

            with open(RESUMES_FILE, "r", encoding="utf-8") as f:

                loaded = json.load(f)

                for key, value in loaded.items():

                    value["path"] = (

                        Path(value.get("path", ""))

                        if value.get("path")

                        else None

                    )

                    resumes_store[key] = value

    except Exception as e:

        logger.warning("Failed to load persisted state: %s", e)





load_state()





def extract_resume_text(file_path: Path) -> str:

    extension = file_path.suffix.lower()



    if extension == ".pdf":

        reader = PdfReader(str(file_path))

        text = ""

        for page in reader.pages:

            text += page.extract_text() or ""

            text += "\n"

        return text



    if extension == ".docx":

        document = Document(str(file_path))

        text = ""

        for paragraph in document.paragraphs:

            text += paragraph.text + "\n"

        return text



    if extension == ".txt":

        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:

            return f.read()



    raise ValueError("Only PDF, DOCX, and TXT files are supported.")





def create_vector_database(resume_text: str, session_id: str = "default"):

    from langchain_text_splitters import RecursiveCharacterTextSplitter

    from langchain_chroma import Chroma

    from langchain_huggingface import HuggingFaceEmbeddings



    splitter = RecursiveCharacterTextSplitter(

        chunk_size=800,

        chunk_overlap=100,

    )

    documents = splitter.create_documents([resume_text])



    embeddings = HuggingFaceEmbeddings(

        model_name="sentence-transformers/all-MiniLM-L6-v2"

    )



    session_chroma_dir = CHROMA_DIR / session_id

    if session_chroma_dir.exists():

        shutil.rmtree(session_chroma_dir)



    vectorstore = Chroma(

        collection_name=f"resume_{session_id}",

        embedding_function=embeddings,

        persist_directory=str(session_chroma_dir),

    )



    vectorstore.add_documents(documents)

    return vectorstore





def generate_next_interview_question(

    resume_text: str,

    current_question_num: int,

    previous_answers: list[str],

) -> str:

    """

    Generates follow-up questions:

    Q1: Introduction

    Q2: Project-based deep dive from Resume

    Q3: Technical stack and problem-solving challenge

    Q4: Architectural or behavioral scenario

    Q5: Wrap-up and future goals

    """

    groq_api_key = os.getenv("GROQ_API_KEY")

    recent_context = " ".join(previous_answers[-2:]) if previous_answers else ""



    if groq_api_key and groq_api_key != "your_groq_api_key_here":

        try:

            from groq import Groq



            client = Groq(api_key=groq_api_key)

            prompt = f"""You are a professional senior technical interviewer.



Candidate Resume Snippet:

{resume_text[:2000]}



Candidate's recent response:

"{recent_context}"



Current Question Number: {current_question_num} of 5.



TASK:

- If Question Number is 2: Ask a specific, deep question about one of the projects or key technologies mentioned in their resume.

- If Question Number is 3: Ask a technical problem-solving question related to their core language or framework (e.g. Python, React, Database, or Backend).

- If Question Number is 4: Ask about a challenging scenario, debugging experience, or architecture decision.

- If Question Number is 5: Ask a final behavioral or wrap-up question.



RULES:

1. Return ONLY the question sentence in English.

2. Do NOT say "Here is your question" or "Sure".

3. Keep it crisp, conversational, and direct."""



            response = client.chat.completions.create(

                model=GROQ_CHAT_MODEL,

                messages=[{"role": "user", "content": prompt}],

                temperature=0.3,

                max_tokens=100,

            )

            question = (

                response.choices[0].message.content.strip().replace('"', "")

            )

            if question:

                return question

        except Exception as e:

            logger.warning("Groq LLM question generation failed: %s", e)



    lower_resume = resume_text.lower() if resume_text else ""



    if current_question_num == 2:

        if "react" in lower_resume or "frontend" in lower_resume:

            return (

                "Could you walk me through one of the primary frontend projects "

                "listed on your resume and explain your architectural choices?"

            )

        if "python" in lower_resume or "machine learning" in lower_resume:

            return (

                "Looking at your resume, could you describe one of your key "

                "Python or ML projects and the core challenge you solved?"

            )

        return (

            "Could you pick one major project from your resume and explain "

            "your specific role, technical architecture, and outcome?"

        )



    if current_question_num == 3:

        return (

            "What was the most difficult technical bug or optimization "

            "challenge you faced in that project, and how did you resolve it?"

        )



    if current_question_num == 4:

        return (

            "How do you ensure test coverage, code quality, and maintainability "

            "when working under tight deadlines?"

        )



    return "Where do you see yourself growing technically over the next two years?"





def generate_first_question(vectorstore=None, resume_text: str = "") -> str:

    return (

        "Let's start with your introduction. Could you please introduce "

        "yourself and tell me about your background?"

    )





@app.get("/")

def home():

    return {

        "message": "AI Interview Backend is running",

        "supported_asr": ["groq (whisper-large-v3)", "huggingface (ASR API)"],

    }





@app.post("/api/analyze_emotion")

async def analyze_emotion_endpoint(audio: UploadFile = File(...)):

    audio_bytes = await audio.read()

    if not audio_bytes:

        raise HTTPException(

            status_code=400,

            detail="Empty audio file provided.",

        )



    return await analyze_emotion(

        audio_bytes=audio_bytes,

        filename=audio.filename or "audio.wav",

    )





@app.post("/api/transcribe")

async def transcribe_endpoint(

    audio: UploadFile = File(...),

    provider: Optional[str] = Query(

        "groq",

        description="Provider: 'groq' (low latency) or 'huggingface'",

    ),

):

    audio_bytes = await audio.read()

    if not audio_bytes:

        raise HTTPException(

            status_code=400,

            detail="Empty audio file provided.",

        )



    return await transcribe_audio(

        audio_bytes=audio_bytes,

        preferred_provider=provider,

        filename=audio.filename or "audio.wav",

    )





@app.post("/api/resume/upload")

async def upload_resume(file: UploadFile = File(...)):

    if not file.filename:

        raise HTTPException(

            status_code=400,

            detail="Resume file is required.",

        )



    extension = Path(file.filename).suffix.lower()

    if extension not in [".pdf", ".docx", ".txt"]:

        raise HTTPException(

            status_code=400,

            detail="Only PDF, DOCX, and TXT files are supported.",

        )



    resume_id = str(uuid.uuid4())

    save_path = UPLOAD_DIR / f"{resume_id}_{file.filename}"



    with open(save_path, "wb") as f:

        f.write(await file.read())



    resume_text = extract_resume_text(save_path)

    resumes_store[resume_id] = {

        "id": resume_id,

        "filename": file.filename,

        "path": save_path,

        "text": resume_text,

    }



    persist_state()

    return {"resumeId": resume_id, "status": "success"}





class StartInterviewBody(BaseModel):

    resumeId: Optional[str] = None

    role: Optional[str] = "Software Engineer"

    company: Optional[str] = "Tech Corp"

    type: Optional[str] = "Mixed"

    difficulty: Optional[str] = "Medium"





@app.post("/api/interview/start")

async def start_interview(body: StartInterviewBody):

    session_id = str(uuid.uuid4())

    resume_text = ""



    if body.resumeId and body.resumeId in resumes_store:

        resume_text = resumes_store[body.resumeId].get("text", "")

    elif resumes_store:

        last_id = list(resumes_store.keys())[-1]

        resume_text = resumes_store[last_id].get("text", "")



    question = generate_first_question(resume_text=resume_text)



    sessions_store[session_id] = {

        "sessionId": session_id,

        "currentQuestion": question,

        "questionNumber": 1,

        "totalQuestions": 5,

        "resume_text": resume_text,

        "role": body.role or "Software Engineer",

        "company": body.company or "Tech Corp",

        "type": body.type or "Mixed",

        "difficulty": body.difficulty or "Medium",

        "date": datetime.now().strftime("%Y-%m-%d"),

        "duration": "0m",

        "status": "In Progress",

        "score": None,

        "current_answer_tokens": [],

        "next_question_pending": False,

        "questions": [

            {

                "id": "q1",

                "number": 1,

                "category": "Introduction & Background",

                "questionText": question,

                "candidateAnswer": "",

                "score": 0,

                "feedback": "",

            }

        ],

        "transcripts": [

            {"speaker": "ai", "text": question, "isFinal": True}

        ],

    }



    persist_state()



    return {

        "sessionId": session_id,

        "question": question,

        "websocketUrl": f"/api/interview/stream?sessionId={session_id}",

        "success": True,

    }





@app.get("/api/interview/{session_id}/report")

def get_report(session_id: str):

    session = sessions_store.get(session_id, {})

    transcripts = session.get("transcripts", [])

    resume_text = session.get("resume_text", "")



    candidate_answers = [

        item["text"]

        for item in transcripts

        if item.get("speaker") == "candidate"

    ]

    answers_text = (

        "\n".join([f"- {answer}" for answer in candidate_answers])

        if candidate_answers

        else "Candidate did not provide verbal responses."

    )



    overall_score = 82

    tech_depth = 84

    comm_score = 80

    confidence = 82

    problem_solving = 85

    strengths = [

        "Clear and structured communication",

        "Good introduction and foundational knowledge",

    ]

    weaknesses = [

        "Could include more specific metrics on project impacts"

    ]

    recommendations = [

        "Use STAR methodology to structure behavioral and technical answers"

    ]



    groq_api_key = os.getenv("GROQ_API_KEY")

    if (

        groq_api_key

        and groq_api_key != "your_groq_api_key_here"

        and candidate_answers

    ):

        try:

            from groq import Groq



            client = Groq(api_key=groq_api_key)

            eval_prompt = f"""You are an expert technical hiring manager evaluating an interview.



Candidate Resume Snippet:

{resume_text[:1500]}



Candidate's Actual Interview Answers Transcribed:

{answers_text}



Evaluate candidate performance and output STRICT JSON format:

{{

  "overallScore": <integer between 65 and 95>,

  "technicalDepth": <integer between 60 and 98>,

  "communication": <integer between 60 and 98>,

  "confidence": <integer between 60 and 98>,

  "problemSolving": <integer between 60 and 98>,

  "strengths": [<2 or 3 specific positive points from what they said>],

  "weaknesses": [<1 or 2 areas where their answer could improve>],

  "recommendations": [<1 or 2 actionable tips>],

  "feedbackSummary": "<short 2 sentence summary>"

}}"""



            response = client.chat.completions.create(

                model=GROQ_CHAT_MODEL,

                messages=[{"role": "user", "content": eval_prompt}],

                temperature=0.2,

                max_tokens=300,

                response_format={"type": "json_object"},

            )



            result = json.loads(response.choices[0].message.content)

            overall_score = result.get("overallScore", overall_score)

            tech_depth = result.get("technicalDepth", tech_depth)

            comm_score = result.get("communication", comm_score)

            confidence = result.get("confidence", confidence)

            problem_solving = result.get("problemSolving", problem_solving)

            strengths = result.get("strengths", strengths)

            weaknesses = result.get("weaknesses", weaknesses)

            recommendations = result.get("recommendations", recommendations)



        except Exception as e:

            logger.warning("Groq LLM evaluation fallback: %s", e)



    ai_question_items = [

        item for item in transcripts if item.get("speaker") == "ai"

    ]

    question_rows = []



    for index, question_item in enumerate(ai_question_items):

        question_number = question_item.get("questionNumber", index + 1)



        answer_item = next(

            (

                item for item in transcripts

                if item.get("speaker") == "candidate"

                and item.get("questionNumber") == question_number

            ),

            None,

        )

        answer = (

            answer_item.get("text", "")

            if answer_item

            else (

                candidate_answers[index]

                if index < len(candidate_answers)

                else "No verbal response recorded."

            )

        )



        question_rows.append({

            "id": f"q{question_number}",

            "number": question_number,

            "category": [

                "Introduction & Background",

                "Project Deep Dive",

                "Technical Stack",

                "Problem Solving",

                "Wrap-up",

            ][min(question_number - 1, 4)],

            "questionText": question_item.get("text", ""),

            "candidateAnswer": answer,

            "score": max(60, min(95, overall_score - 2 + (index % 3))),

            "evaluation": strengths[0] if strengths else "Response recorded.",

            "feedback": (

                recommendations[0]

                if recommendations

                else "Keep answers specific and structured."

            ),

            "speechAnalysis": "Speech captured via Whisper ASR.",

            "emotionAnalysis": "Not evaluated in this session.",

            "communicationSignals": "Transcript-based evaluation.",

        })



    if session:

        session["score"] = overall_score

        session["status"] = "Completed"

        persist_state()



    emotion_map = session.get("emotion_data", {})

    ser_analysis = aggregate_emotion_data(emotion_map) if emotion_map else None



    for row in question_rows:

        emotion_result = emotion_map.get(str(row["number"]))

        if emotion_result:

            row["serResult"] = {

                "dominant_emotion": emotion_result.get(

                    "dominant_emotion", "Neutral"

                ),

                "confidence": emotion_result.get("confidence", 0.0),

                "color": emotion_result.get("color", "#6b7280"),

                "insight": emotion_result.get("insight", ""),

                "scores": emotion_result.get("scores", []),

            }

            row["emotionAnalysis"] = (

                f"{emotion_result.get('dominant_emotion', 'Neutral')} "

                f"({emotion_result.get('confidence', 0.0):.1f}% confidence) — "

                f"{emotion_result.get('insight', '')}"

            )

        else:

            row["emotionAnalysis"] = "SER data not captured for this session."



    return {

        "sessionId": session_id,

        "role": session.get("role", "Software Engineer"),

        "company": session.get("company", "Tech Company"),

        "date": session.get("date", datetime.now().strftime("%Y-%m-%d")),

        "overallScore": overall_score,

        "strengths": strengths,

        "weaknesses": weaknesses,

        "recommendations": recommendations,

        "breakdown": [

            {"label": "Technical Depth", "score": tech_depth},

            {"label": "Communication", "score": comm_score},

            {"label": "Confidence", "score": confidence},

            {"label": "Problem Solving", "score": problem_solving},

        ],

        "scoreProgression": [

            {"date": "Q1", "score": max(50, overall_score - 4)},

            {"date": "Q2", "score": overall_score},

            {"date": "Q3", "score": min(98, overall_score + 3)},

        ],

        "serAnalysis": ser_analysis,

        "questions": question_rows,

    }





@app.get("/api/interviews")

def get_history():

    return [

        {

            "id": session_id,

            "date": session.get(

                "date", datetime.now().strftime("%Y-%m-%d")

            ),

            "company": session.get("company", "Tech Corp"),

            "role": session.get("role", "Software Engineer"),

            "type": session.get("type", "Mixed"),

            "score": session.get("score"),

            "duration": session.get("duration", "15m"),

            "status": session.get("status", "Completed"),

        }

        for session_id, session in sessions_store.items()

    ]





@app.websocket("/api/interview/stream")

async def websocket_interview_stream(

    websocket: WebSocket,

    sessionId: str = Query("default"),

):

    await websocket.accept()

    logger.info("WebSocket client connected for session: %s", sessionId)



    session = sessions_store.setdefault(sessionId, {

        "sessionId": sessionId,

        "currentQuestion": (

            "Let's start with your introduction. "

            "Could you please introduce yourself?"

        ),

        "questionNumber": 1,

        "totalQuestions": 5,

        "transcripts": [],

        "current_answer_tokens": [],

        "status": "In Progress",

    })



    session.setdefault("transcripts", [])

    session.setdefault("current_answer_tokens", [])

    session.setdefault("next_question_pending", False)



    async def send_current_question():

        question_number = session.get("questionNumber", 1)

        await websocket.send_json({

            "event": "question",

            "payload": {

                "id": f"q{question_number}",

                "number": question_number,

                "total": session.get("totalQuestions", 5),

                "text": session.get("currentQuestion", ""),

                "category": (

                    "Introduction"

                    if question_number == 1

                    else "Project Deep Dive"

                    if question_number == 2

                    else "Technical Stack"

                ),

                "difficulty": session.get("difficulty", "Medium"),

                "type": session.get("type", "General"),

            },

        })



    async def advance_to_next_question():

        if session.get("next_question_pending"):

            return



        session["next_question_pending"] = True



        current_question_number = session.get("questionNumber", 1)

        total_questions = session.get("totalQuestions", 5)



        answer_parts = session.get("current_answer_tokens", [])

        current_answer = " ".join(

            part.strip() for part in answer_parts if part and part.strip()

        ).strip()



        current_answer = re.sub(

            r"\bnext\s+question\b[\s.!?,;:]\*$",

            "",

            current_answer,

            flags=re.IGNORECASE,

        ).strip()



        if current_answer:

            session.setdefault("transcripts", []).append({

                "speaker": "candidate",

                "text": current_answer,

                "isFinal": True,

                "questionNumber": current_question_number,

            })



        session["current_answer_tokens"] = []

        persist_state()



        if current_question_number >= total_questions:

            session["status"] = "Completed"

            persist_state()

            await websocket.send_json({

                "event": "completed",

                "payload": {"sessionId": sessionId},

            })

            return



        next_question_number = current_question_number + 1

        resume_text = session.get("resume_text", "")



        if not resume_text and resumes_store:

            last_resume_id = list(resumes_store.keys())[-1]

            resume_text = resumes_store[last_resume_id].get("text", "")



        candidate_answers = [

            item["text"]

            for item in session.get("transcripts", [])

            if item.get("speaker") == "candidate"

        ]



        next_question_text = generate_next_interview_question(

            resume_text=resume_text,

            current_question_num=next_question_number,

            previous_answers=candidate_answers,

        )



        session["questionNumber"] = next_question_number

        session["currentQuestion"] = next_question_text

        session["next_question_pending"] = False



        session.setdefault("transcripts", []).append({

            "speaker": "ai",

            "text": next_question_text,

            "isFinal": True,

            "questionNumber": next_question_number,

        })



        persist_state()



        # Send only the question event. The frontend uses this event

        # to update currentQuestion; sending a second event immediately

        # afterward can overwrite it in useWebSocket's lastEvent state.

        await send_current_question()



    await send_current_question()



    try:

        while True:

            raw_message = await websocket.receive_text()

            data = json.loads(raw_message)



            event = data.get("event")

            payload = data.get("payload") or {}



            if event == "audio_chunk":

                encoded_audio = payload.get("data", "")

                if not encoded_audio:

                    continue



                if "," in encoded_audio:

                    encoded_audio = encoded_audio.split(",", 1)[1]



                try:

                    audio_bytes = base64.b64decode(encoded_audio)



                    transcription_result = await transcribe_audio(

                        audio_bytes=audio_bytes,

                        preferred_provider="groq",

                        filename="recording.webm",

                    )



                    transcription_text = (

                        transcription_result.get("text", "").strip()

                    )



                    if (

                        not transcription_text

                        or transcription_result.get("provider") == "mock_fallback"

                    ):

                        continue



                    session.setdefault("current_answer_tokens", []).append(

                        transcription_text

                    )

                    persist_state()



                    await websocket.send_json({

                        "event": "transcript_update",

                        "payload": {

                            "speaker": "candidate",

                            "text": transcription_text,

                            "isFinal": True,

                            "latency_ms": transcription_result.get(

                                "latency_ms", 0

                            ),

                            "provider": transcription_result.get(

                                "provider", "groq"

                            ),

                        },

                    })



                    try:

                        emotion_result = await analyze_emotion(

                            audio_bytes=audio_bytes,

                            filename="recording.webm",

                        )



                        question_number = session.get("questionNumber", 1)

                        session.setdefault("emotion_data", {})[

                            str(question_number)

                        ] = emotion_result

                        persist_state()



                        await websocket.send_json({

                            "event": "emotion_update",

                            "payload": {

                                "questionNumber": question_number,

                                "dominant_emotion": emotion_result.get(

                                    "dominant_emotion", "Neutral"

                                ),

                                "confidence": emotion_result.get(

                                    "confidence", 0.0

                                ),

                                "color": emotion_result.get(

                                    "color", "#6b7280"

                                ),

                                "insight": emotion_result.get("insight", ""),

                                "scores": emotion_result.get("scores", []),

                            },

                        })

                    except Exception as ser_error:

                        logger.warning(

                            "SER analysis failed (non-fatal): %s",

                            ser_error,

                        )



                except Exception as audio_error:

                    logger.exception("Error processing audio chunk")

                    await websocket.send_json({

                        "event": "error",

                        "payload": {"message": str(audio_error)},

                    })



            elif event == "next_question":

                await advance_to_next_question()
            elif event == "video_frame":
                image_data = payload.get("image", "")
                if not image_data:
                    continue

                face_result = await asyncio.to_thread(
                    analyze_face_frame,
                    image_data,
                )

                await websocket.send_json({
                    "event": "face_monitor",
                    "payload": face_result,
                })



            elif event == "end":

                session["status"] = "Completed"

                persist_state()

                await websocket.send_json({

                    "event": "completed",

                    "payload": {"sessionId": sessionId},

                })

                break



    except WebSocketDisconnect:

        logger.info("WebSocket client disconnected: %s", sessionId)



    except Exception as websocket_error:

        logger.exception("WebSocket error")

        try:

            await websocket.send_json({

                "event": "error",

                "payload": {"message": str(websocket_error)},

            })

        except Exception:

            pass
