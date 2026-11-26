

"use client";



import React, { useEffect, useMemo, useRef } from 'react';

import { useParams } from 'next/navigation';

import {

  Mic,

  MicOff,

  Video,

  VideoOff,

  Activity,

  Wifi,

  WifiOff

} from 'lucide-react';



import { useInterview } from '../../../hooks/useInterview';

import { useMediaStream } from '../../../hooks/useMediaStream';

import styles from './InterviewRoom.module.css';



export default function InterviewRoom() {

  const params = useParams();

  const sessionId = params?.id as string;



  const {

    status,

    interviewState,

    currentQuestion,

    transcript,

    emotionData,

    faceMonitorData,

    formattedTime,

    sendAudio,

    sendVideo,

    endInterview

  } = useInterview(sessionId || '');



  const {

    stream,

    isCameraEnabled,

    isMicrophoneEnabled,

    error: mediaError,

    start: startMedia,

    toggleCamera,

    toggleMicrophone

  } = useMediaStream();



  const videoRef = useRef<HTMLVideoElement>(null);

  const transcriptEndRef = useRef<HTMLDivElement>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);



  // Initialize camera and microphone.
  useEffect(() => {

    startMedia();

  }, [startMedia]);



  // Record audio and send chunks for transcription.
  useEffect(() => {

    if (!stream || !isMicrophoneEnabled || status !== 'connected') {

      if (

        mediaRecorderRef.current &&

        mediaRecorderRef.current.state !== 'inactive'

      ) {

        mediaRecorderRef.current.stop();

      }

      return;

    }



    let interval: ReturnType<typeof setInterval> | undefined;



    try {

      const audioTracks = stream.getAudioTracks();

      if (audioTracks.length === 0) return;



      const audioStream = new MediaStream(audioTracks);



      const mimeType = MediaRecorder.isTypeSupported(

        'audio/webm;codecs=opus'

      )

        ? 'audio/webm;codecs=opus'

        : 'audio/webm';



      let chunks: Blob[] = [];

      const recorder = new MediaRecorder(audioStream, { mimeType });



      mediaRecorderRef.current = recorder;



      recorder.ondataavailable = (event) => {

        if (event.data && event.data.size > 0) {

          chunks.push(event.data);

        }

      };



      recorder.onstop = () => {

        if (chunks.length === 0) return;



        const completeBlob = new Blob(chunks, { type: mimeType });

        chunks = [];



        const reader = new FileReader();



        reader.onloadend = () => {

          const base64Data = reader.result as string;

          if (base64Data) {

            sendAudio(base64Data);

          }

        };



        reader.readAsDataURL(completeBlob);

      };



      recorder.start();



      interval = setInterval(() => {

        if (recorder.state === 'recording') {

          recorder.stop();



          if (stream.active && isMicrophoneEnabled) {

            recorder.start();

          }

        }

      }, 4500);



      return () => {

        if (interval) clearInterval(interval);



        if (recorder.state !== 'inactive') {

          recorder.stop();

        }

      };

    } catch (error) {

      console.warn('MediaRecorder error for speech recognition:', error);

    }

  }, [stream, isMicrophoneEnabled, status, sendAudio]);



  // Attach camera stream to the video element.
  useEffect(() => {

    if (videoRef.current && stream) {

      videoRef.current.srcObject = stream;

    }

  }, [stream, isCameraEnabled]);



  // Send camera frames to the backend for face and head-direction monitoring.
  useEffect(() => {
    if (
      !stream ||
      !isCameraEnabled ||
      mediaError ||
      status !== 'connected'
    ) {
      return;
    }

    const interval = setInterval(() => {
      const video = videoRef.current;

      if (
        !video ||
        video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA ||
        video.videoWidth === 0 ||
        video.videoHeight === 0
      ) {
        return;
      }

      const canvas = document.createElement('canvas');
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;

      const context = canvas.getContext('2d');
      if (!context) return;

      context.drawImage(video, 0, 0, canvas.width, canvas.height);

      const imageData = canvas.toDataURL('image/jpeg', 0.7);
      sendVideo(imageData);
    }, 1500);

    return () => clearInterval(interval);
  }, [stream, isCameraEnabled, mediaError, status, sendVideo]);



  // Determine whether the latest face-monitoring result requires a warning.
  const faceWarning = useMemo(() => {
    if (!faceMonitorData) return null;

    if (faceMonitorData.status === 'no_face') {
      return 'No face detected. Please stay in front of the camera.';
    }

    if (faceMonitorData.status === 'multiple_faces') {
      return 'Multiple faces detected. Only the candidate should be visible.';
    }

    if (faceMonitorData.status === 'face_detected') {
      switch (faceMonitorData.direction) {
        case 'looking_left':
          return 'Looking left detected. Please face the camera.';
        case 'looking_right':
          return 'Looking right detected. Please face the camera.';
        case 'looking_up':
          return 'Looking up detected. Please keep your head straight.';
        case 'looking_down':
          return 'Looking down detected. Please keep your head straight.';
        default:
          return null;
      }
    }

    return null;
  }, [faceMonitorData]);



  // Combine consecutive transcript chunks from the same speaker.
  // This keeps words and phrases together in paragraph form.
  const groupedTranscript = useMemo(() => {

    return transcript.reduce<

      { speaker: 'ai' | 'candidate'; text: string; isFinal: boolean }[]

    >((groups, line) => {

      const text = line.text?.trim();



      if (!text) return groups;



      const previous = groups[groups.length - 1];



      if (previous && previous.speaker === line.speaker) {

        previous.text = `${previous.text} ${text}`.trim();

        previous.isFinal = line.isFinal;

      } else {

        groups.push({

          speaker: line.speaker,

          text,

          isFinal: line.isFinal

        });

      }



      return groups;

    }, []);

  }, [transcript]);



  // Scroll to the latest transcript content.
  useEffect(() => {

    transcriptEndRef.current?.scrollIntoView({

      behavior: 'smooth',

      block: 'end'

    });

  }, [groupedTranscript]);



  // Connection and interview status.
  let statusText = 'Connecting...';

  let isStatusActive = false;

  let isStatusError = false;



  if (status === 'error' || status === 'disconnected') {

    statusText = 'Connection interrupted';

    isStatusError = true;

  } else if (status === 'reconnecting') {

    statusText = 'Reconnecting...';

    isStatusError = true;

  } else if (status === 'connected') {

    isStatusActive = true;



    switch (interviewState) {

      case 'setup':

        statusText = 'Preparing interview...';

        break;

      case 'listening':

        statusText = 'Listening';

        break;

      case 'processing':

        statusText = 'Processing...';

        break;

      case 'evaluating':

        statusText = 'Evaluating response...';

        break;

      case 'completed':

        statusText = 'Interview concluded';

        isStatusActive = false;

        break;

    }

  }



  const questionNumberStr = currentQuestion

    ? `Question ${String(currentQuestion.number).padStart(2, '0')} / ${String(

        currentQuestion.total

      ).padStart(2, '0')}`

    : 'Initializing...';



  const questionText = currentQuestion

    ? currentQuestion.text

    : status === 'error'

      ? 'Cannot reach server. Retrying...'

      : 'Waiting for next question...';



  return (

    <div className={styles.container}>
      {faceWarning && isCameraEnabled && !mediaError && interviewState !== 'completed' && (
        <div
          role="alert"
          aria-live="assertive"
          style={{
            position: 'fixed',
            inset: 0,
            zIndex: 10000,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '20px',
            pointerEvents: 'none'
          }}
        >
          <div
            style={{
              width: 'min(460px, 100%)',
              padding: '20px 24px',
              border: '1px solid #fca5a5',
              borderRadius: '12px',
              background: 'rgba(127, 29, 29, 0.97)',
              boxShadow: '0 12px 40px rgba(0, 0, 0, 0.45)',
              color: '#fff',
              textAlign: 'center',
              fontSize: '15px',
              fontWeight: 600,
              lineHeight: 1.5
            }}
          >
            <div style={{ fontSize: '13px', letterSpacing: '0.08em', marginBottom: '8px' }}>
              PROCTORING WARNING
            </div>
            {faceWarning}
          </div>
        </div>
      )}

      {/* Top bar */}

      <header className={styles.topBar}>

        <div className={styles.brand}>AI INTERVIEW</div>



        <div className={styles.centerMeta}>

          <span>{questionNumberStr}</span>

          <span className={styles.time}>{formattedTime}</span>

        </div>



        <button

          className={styles.endButton}

          onClick={endInterview}

          disabled={interviewState === 'completed'}

        >

          End interview

        </button>

      </header>



      {/* Main content */}

      <main className={styles.main}>

        {/* Question panel */}

        <section className={styles.questionPanel}>

          <div className={styles.statusIndicator}>

            <div

              className={`${styles.statusDot} ${

                isStatusActive ? styles.active : ''

              } ${isStatusError ? styles.error : ''}`}

            />

            <span>{statusText}</span>

          </div>



          <div className={styles.questionNumber}>

            {questionNumberStr}

          </div>



          <h2

            className={`${styles.questionText} animate-fade-in`}

            key={currentQuestion?.id || 'empty'}

          >

            {questionText}

          </h2>



          {currentQuestion && (

            <div className={`${styles.questionMetadata} animate-fade-in`}>

              <span className={styles.metaBadge}>

                {currentQuestion.type}

              </span>

              <span className={styles.metaBadge}>

                {currentQuestion.difficulty}

              </span>

              <span className={styles.metaBadge}>

                {currentQuestion.category}

              </span>

            </div>

          )}

        </section>



        {/* Candidate panel */}

        <aside className={styles.candidatePanel}>

          <div className={styles.videoWrapper}>

            {!isCameraEnabled || mediaError ? (

              <div

                style={{

                  display: 'flex',

                  alignItems: 'center',

                  justifyContent: 'center',

                  height: '100%',

                  backgroundColor: 'var(--color-gray-900)'

                }}

              >

                {mediaError ? (

                  <div

                    style={{

                      fontSize: '11px',

                      color: '#f87171',

                      padding: '16px',

                      textAlign: 'center',

                      maxWidth: '240px',

                      lineHeight: 1.5,

                      display: 'flex',

                      flexDirection: 'column',

                      alignItems: 'center',

                      gap: '8px'

                    }}

                  >

                    <span>{mediaError.message}</span>



                    <button

                      onClick={() => startMedia()}

                      style={{

                        padding: '6px 14px',

                        backgroundColor: '#2563eb',

                        color: '#fff',

                        border: 'none',

                        borderRadius: '4px',

                        cursor: 'pointer',

                        fontSize: '12px',

                        fontWeight: 500

                      }}

                    >

                      Enable Camera & Mic

                    </button>

                  </div>

                ) : (

                  <div

                    style={{

                      display: 'flex',

                      flexDirection: 'column',

                      alignItems: 'center',

                      gap: '10px'

                    }}

                  >

                    <div

                      style={{

                        width: '64px',

                        height: '64px',

                        borderRadius: '50%',

                        backgroundColor: 'var(--color-gray-800)',

                        border: '1px solid var(--color-gray-700)',

                        display: 'flex',

                        alignItems: 'center',

                        justifyContent: 'center',

                        fontSize: '20px',

                        color: 'var(--color-gray-400)',

                        fontWeight: 500

                      }}

                    >

                      YOU

                    </div>



                    <button

                      onClick={() => startMedia()}

                      style={{

                        padding: '4px 10px',

                        backgroundColor: '#374151',

                        color: '#d1d5db',

                        border: '1px solid #4b5563',

                        borderRadius: '4px',

                        cursor: 'pointer',

                        fontSize: '11px'

                      }}

                    >

                      Turn On Camera

                    </button>

                  </div>

                )}

              </div>

            ) : (

              <video

                ref={videoRef}

                autoPlay

                playsInline

                muted

                className={styles.video}

              />

            )}



            <div className={styles.videoOverlay}>

              <div className={styles.camMicStatus}>

                <button

                  onClick={toggleCamera}

                  style={{ display: 'flex' }}

                  aria-label="Toggle Camera"

                >

                  {isCameraEnabled ? (

                    <Video className={styles.icon} />

                  ) : (

                    <VideoOff

                      className={styles.icon}

                      color="#ef4444"

                    />

                  )}

                </button>



                <button

                  onClick={toggleMicrophone}

                  style={{ display: 'flex' }}

                  aria-label="Toggle Microphone"

                >

                  {isMicrophoneEnabled ? (

                    <Mic className={styles.icon} />

                  ) : (

                    <MicOff

                      className={styles.icon}

                      color="#ef4444"

                    />

                  )}

                </button>

              </div>



              <div className={styles.recIndicator}>

                <div className={styles.recDot} /> REC

              </div>

            </div>

          </div>



          {/* Diagnostics */}

          <div className={styles.diagnostics}>

            <div className={styles.diagRow}>

              <span>Connection</span>

              {status === 'connected' ? (

                <Wifi size={12} color="#16a34a" />

              ) : (

                <WifiOff size={12} color="#dc2626" />

              )}

            </div>



            <div className={styles.diagRow}>

              <span>Latency</span>

              <span>{status === 'connected' ? 'Connected' : '--'}</span>

            </div>



            <div className={styles.diagRow}>

              <span>Whisper ASR</span>

              <span>

                {interviewState === 'listening' ? 'Active' : 'Idle'}

              </span>

            </div>



            <div className={styles.diagRow}>

              <span>SER Emotion</span>

              <span

                style={{

                  color: emotionData?.dominant_emotion ? '#10b981' : 'var(--color-gray-500)',

                  fontWeight: emotionData ? 600 : 400,

                }}

              >

                {emotionData

                  ? `${emotionData.dominant_emotion} (${emotionData.confidence.toFixed(0)}%)`

                  : 'Analysing...'}

              </span>

            </div>



            {emotionData && (

              <div

                style={{

                  marginTop: '8px',

                  padding: '8px',

                  background: 'rgba(255,255,255,0.03)',

                  borderRadius: '4px',

                  border: '1px solid var(--color-gray-800)',

                  fontSize: '10px',

                  color: 'var(--color-gray-400)',

                  lineHeight: 1.5,

                }}

              >

                {emotionData.insight}

              </div>

            )}

          </div>

        </aside>



        {/* Live transcript panel */}

        <section className={styles.transcriptPanel}>

          {groupedTranscript.length === 0 && (

            <div

              style={{

                color: 'var(--color-gray-500)',

                fontSize: '13px',

                fontStyle: 'italic',

                display: 'flex',

                alignItems: 'center',

                gap: '8px'

              }}

            >

              <Activity size={14} />

              Live transcript will appear here

            </div>

          )}



          {groupedTranscript.map((line, index) => (

            <div

              key={`${line.speaker}-${index}`}

              className={styles.transcriptLine}

              style={{

                display: 'block',

                width: '100%',

                marginBottom: '12px'

              }}

            >

              <span

                className={styles.speakerName}

                style={{ marginRight: '8px' }}

              >

                {line.speaker === 'ai' ? 'Interviewer:' : 'You:'}

              </span>



              <span

                className={`${styles.speakerText} ${

                  line.speaker === 'candidate' ? styles.candidate : ''

                } ${!line.isFinal ? styles.notFinal : ''}`}

                style={{

                  display: 'inline',

                  whiteSpace: 'normal',

                  overflowWrap: 'break-word',

                  wordBreak: 'normal',

                  lineHeight: 1.6

                }}

              >

                {line.text}

              </span>

            </div>

          ))}



          <div ref={transcriptEndRef} />

        </section>

      </main>

    </div>

  );

}
