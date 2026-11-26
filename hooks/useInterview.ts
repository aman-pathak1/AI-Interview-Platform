
import { useState, useEffect, useCallback, useRef } from 'react';
import { useWebSocket } from './useWebSocket';
import {
  InterviewState,
  QuestionPayload,
  TranscriptPayload,
  EmotionUpdatePayload,
  FaceMonitorPayload
} from '../services/interviewSocket';
import { useRouter } from 'next/navigation';

export function useInterview(sessionId: string) {
  const {
    status,
    lastEvent,
    sendAudio,
    sendVideo,
    sendNextQuestion,
    sendEnd
  } = useWebSocket(sessionId);

  const router = useRouter();

  const [interviewState, setInterviewState] =
    useState<InterviewState>('setup');

  const [currentQuestion, setCurrentQuestion] =
    useState<QuestionPayload | null>(null);

  const [transcript, setTranscript] =
    useState<TranscriptPayload[]>([]);

  const [emotionData, setEmotionData] =
    useState<EmotionUpdatePayload | null>(null);

  const [faceMonitorData, setFaceMonitorData] =
    useState<FaceMonitorPayload | null>(null);

  const [timeRemaining, setTimeRemaining] =
    useState<number>(45 * 60);

  const candidateAnswerRef = useRef('');
  const nextQuestionPendingRef = useRef(false);
  const processedCommandRef = useRef(false);
  const interviewStateRef = useRef<InterviewState>('setup');

  const updateInterviewState = useCallback((state: InterviewState) => {
    interviewStateRef.current = state;
    setInterviewState(state);
  }, []);

  const hasNextQuestionCommand = (value: string) =>
    /\bnext\s+question\b[\s.!?,;:]*$/i.test(value);

  const removeNextQuestionCommand = (value: string) =>
    value.replace(/\bnext\s+question\b[\s.!?,;:]*$/i, '').trim();

  const updateCandidateTranscript = useCallback(
    (payload: TranscriptPayload, text: string, isFinal: boolean) => {
      setTranscript(prev => {
        const updated = [...prev];
        const lastIndex = updated.length - 1;
        const last = updated[lastIndex];

        if (last && last.speaker === 'candidate') {
          updated[lastIndex] = { ...payload, text, isFinal };
          return updated;
        }

        return [...updated, { ...payload, text, isFinal }];
      });
    },
    []
  );

  useEffect(() => {
    if (!lastEvent) return;

    switch (lastEvent.event) {
      case 'connected':
        break;

      case 'question':
      case 'next_question': {
        const question = lastEvent.payload as QuestionPayload;
        if (!question) break;

        setCurrentQuestion(question);
        candidateAnswerRef.current = '';
        nextQuestionPendingRef.current = false;
        processedCommandRef.current = false;
        updateInterviewState('listening');
        break;
      }

      case 'transcript_update': {
        const payload = lastEvent.payload as TranscriptPayload;
        if (!payload || !payload.text?.trim()) break;

        const text = payload.text.trim();

        if (payload.speaker === 'candidate') {
          if (nextQuestionPendingRef.current) break;

          if (!payload.isFinal) {
            const preview = [
              candidateAnswerRef.current,
              text
            ].filter(Boolean).join(' ').trim();

            updateCandidateTranscript(payload, preview, false);
            break;
          }

          const combined = [
            candidateAnswerRef.current,
            text
          ].filter(Boolean).join(' ').trim();

          candidateAnswerRef.current = combined;

          if (
            hasNextQuestionCommand(combined) &&
            !processedCommandRef.current &&
            interviewStateRef.current !== 'completed'
          ) {
            processedCommandRef.current = true;
            nextQuestionPendingRef.current = true;

            const answerWithoutCommand =
              removeNextQuestionCommand(combined);

            candidateAnswerRef.current = answerWithoutCommand;

            updateCandidateTranscript(
              payload,
              answerWithoutCommand,
              true
            );

            sendNextQuestion();
            break;
          }

          updateCandidateTranscript(payload, combined, true);
          break;
        }

        if (payload.speaker === 'ai') {
          setTranscript(prev => [
            ...prev,
            { ...payload, text, isFinal: true }
          ]);
        }

        break;
      }

      case 'analysis':
        updateInterviewState('processing');
        break;

      case 'evaluation_result':
        updateInterviewState('evaluating');
        break;

      case 'emotion_update': {
        const emotion = lastEvent.payload as EmotionUpdatePayload;
        if (emotion) setEmotionData(emotion);
        break;
      }

      case 'face_monitor': {
        const faceData = lastEvent.payload as FaceMonitorPayload;
        if (faceData) setFaceMonitorData(faceData);
        break;
      }

      case 'completed':
        updateInterviewState('completed');
        router.push(`/reports/${sessionId}`);
        break;

      case 'error':
        console.error('Interview error:', lastEvent.payload);
        nextQuestionPendingRef.current = false;
        processedCommandRef.current = false;
        break;
    }
  }, [
    lastEvent,
    router,
    sessionId,
    sendNextQuestion,
    updateInterviewState,
    updateCandidateTranscript
  ]);

  useEffect(() => {
    if (status !== 'connected' || interviewState === 'completed') {
      return;
    }

    const interval = setInterval(() => {
      setTimeRemaining(prev => Math.max(0, prev - 1));
    }, 1000);

    return () => clearInterval(interval);
  }, [status, interviewState]);

  const formattedTime = `${String(
    Math.floor(timeRemaining / 60)
  ).padStart(2, '0')}:${String(
    timeRemaining % 60
  ).padStart(2, '0')}`;

  const requestNextQuestion = useCallback(() => {
    if (
      interviewStateRef.current === 'completed' ||
      nextQuestionPendingRef.current
    ) {
      return;
    }

    nextQuestionPendingRef.current = true;
    processedCommandRef.current = true;
    sendNextQuestion();
  }, [sendNextQuestion]);

  const endInterview = useCallback(() => {
    sendEnd();
    updateInterviewState('completed');
    router.push(`/reports/${sessionId}`);
  }, [sendEnd, router, sessionId, updateInterviewState]);

  return {
    status,
    interviewState,
    currentQuestion,
    transcript,
    emotionData,
    faceMonitorData,
    formattedTime,
    sendAudio,
    sendVideo,
    requestNextQuestion,
    endInterview
  };
}
