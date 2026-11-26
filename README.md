# AI Interview Platform

An AI-powered interview platform designed to simulate real interview experiences, analyze candidate responses, and provide structured feedback. The platform combines speech processing, emotion recognition, and AI-based analysis to make interview preparation more interactive and effective.

## Overview

AI Interview Platform aims to help candidates practice interviews in a realistic environment. It integrates audio processing and AI technologies to analyze spoken responses and support a more comprehensive interview experience.

The platform includes a web-based interface and a backend service responsible for handling interview sessions, processing audio, and managing application data.

## Key Features

- **AI-Powered Interviews:** Conduct interactive interview practice sessions.
- **Speech Recognition:** Convert spoken responses into text using an Automatic Speech Recognition (ASR) system.
- **Speech Emotion Recognition:** Analyze emotional characteristics in speech using a locally hosted deep learning model.
- **Interview Analysis:** Process candidate responses to support performance evaluation.
- **Resume-Based Interview Preparation:** Use resume-related information to support personalized interview experiences.
- **Session Management:** Manage interview sessions and associated candidate information.
- **Real-Time Communication:** Support communication between the frontend and backend using WebSockets.

## Technology Stack

### Frontend
- Next.js
- React
- TypeScript

### Backend
- Python
- FastAPI
- WebSockets

### AI and Machine Learning
- Automatic Speech Recognition (ASR)
- Speech Emotion Recognition (SER)
- Whisper
- Transformers
- PyTorch
- LangChain

### Database and Storage
- PostgreSQL
- ChromaDB

### Development and Deployment
- Git
- GitHub
- Docker

## Project Architecture

The platform follows a frontend-backend architecture.

1. The frontend provides the interview interface and communicates with the backend.
2. The backend manages interview sessions and coordinates AI processing.
3. The ASR component converts candidate speech into text.
4. The SER component analyzes emotional characteristics from audio.
5. The AI processing pipeline uses the available candidate and interview information to support response analysis.
6. PostgreSQL and ChromaDB support structured data storage and retrieval.

## Project Structure

```text
AI-Interview-Platform/
│
├── app/
├── components/
├── hooks/
├── services/
│   ├── asr_service.py
│   └── ser_service.py
│
├── src/
├── whisper_model/
├── main.py
├── requirements.txt
├── next.config.mjs
├── next-env.d.ts
├── .gitignore
└── README.md
```

## Getting Started

### Prerequisites

Make sure the following tools are installed:

- Python
- Node.js and npm
- Git

### Clone the Repository

```bash
git clone https://github.com/aman-pathak1/AI-Interview-Platform.git
cd AI-Interview-Platform
```

### Backend Setup

Create and activate a Python virtual environment:

```bash
python -m venv venv
```

Install the backend dependencies:

```bash
pip install -r requirements.txt
```

Configure the required environment variables in a `.env` file before starting the backend.

### Frontend Setup

Install the frontend dependencies:

```bash
npm install
```

Start the development server:

```bash
npm run dev
```

Start the backend using the appropriate FastAPI entry point configured in the project.

## Environment Configuration

Add the environment variables required by the application to a local `.env` file.

Do not commit API keys, database credentials, secret tokens, or other sensitive configuration values to GitHub.

## Future Improvements

- Improve interview evaluation and feedback generation.
- Enhance speech emotion recognition accuracy.
- Expand support for different interview categories.
- Improve real-time response processing.
- Add more detailed interview performance analytics.

## Author

**Aman Pathak**

GitHub: [aman-pathak1](https://github.com/aman-pathak1)

---

*AI Interview Platform — Building smarter and more effective interview preparation experiences.*