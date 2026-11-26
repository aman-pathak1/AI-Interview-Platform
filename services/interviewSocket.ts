
export type WebSocketStatus =
  | 'connecting'
  | 'connected'
  | 'reconnecting'
  | 'disconnected'
  | 'error';

export type InterviewState =
  | 'setup'
  | 'listening'
  | 'processing'
  | 'evaluating'
  | 'completed';

export interface InterviewEvent {
  event:
    | 'connected'
    | 'question'
    | 'transcript_update'
    | 'analysis'
    | 'evaluation_result'
    | 'next_question'
    | 'emotion_update'
    | 'face_monitor'
    | 'completed'
    | 'error';
  payload: any;
}

export interface QuestionPayload {
  id: string;
  number: number;
  total: number;
  text: string;
  category: string;
  difficulty: string;
  type: string;
}

export interface TranscriptPayload {
  speaker: 'ai' | 'candidate';
  text: string;
  isFinal: boolean;
}

export interface EmotionScore {
  emotion: string;
  score: number;
}

export interface EmotionUpdatePayload {
  questionNumber: number;
  dominant_emotion: string;
  confidence: number;
  color: string;
  insight: string;
  scores: EmotionScore[];
}

export interface FaceMonitorPayload {
  status:
    | 'no_face'
    | 'multiple_faces'
    | 'face_detected'
    | 'analysis_error';

  direction?: 
    | 'looking_left'
    | 'looking_right'
    | 'looking_up'
    | 'looking_down'
    | 'center';

  face_count?: number;
  message?: string;
}

export class InterviewSocketService {
  private ws: WebSocket | null = null;
  private url: string;
  private onMessage: (event: InterviewEvent) => void;
  private onStatusChange: (status: WebSocketStatus) => void;
  private reconnectAttempts = 0;
  private maxReconnects = 5;
  private shouldReconnect = true;

  constructor(
    sessionId: string,
    onMessage: (event: InterviewEvent) => void,
    onStatusChange: (status: WebSocketStatus) => void
  ) {
    const protocol =
      window.location.protocol === 'https:' ? 'wss:' : 'ws:';

    let host = window.location.host;

    if (host.includes(':3000')) {
      host = host.replace(':3000', ':8000');
    }

    this.url = `${protocol}//${host}/api/interview/stream?sessionId=${encodeURIComponent(sessionId)}`;
    this.onMessage = onMessage;
    this.onStatusChange = onStatusChange;
  }

  connect() {
    this.shouldReconnect = true;
    this.onStatusChange('connecting');

    try {
      this.ws = new WebSocket(this.url);

      this.ws.onopen = () => {
        this.reconnectAttempts = 0;
        this.onStatusChange('connected');

        this.onMessage({
          event: 'connected',
          payload: { status: 'ready' }
        });
      };

      this.ws.onmessage = (e) => {
        try {
          const data = JSON.parse(e.data) as InterviewEvent;
          this.onMessage(data);
        } catch (err) {
          console.error('Failed to parse WS message', err);
        }
      };

      this.ws.onclose = () => {
        if (!this.shouldReconnect) {
          this.onStatusChange('disconnected');
          return;
        }

        if (this.reconnectAttempts < this.maxReconnects) {
          this.onStatusChange('reconnecting');

          const delay =
            1000 * Math.pow(2, this.reconnectAttempts);

          setTimeout(() => {
            if (!this.shouldReconnect) return;

            this.reconnectAttempts++;
            this.connect();
          }, delay);
        } else {
          this.onStatusChange('disconnected');
        }
      };

      this.ws.onerror = () => {
        this.onStatusChange('error');
      };
    } catch (error) {
      console.error('WebSocket connection failed:', error);
      this.onStatusChange('error');
    }
  }

  sendAudioChunk(base64Data: string) {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(
        JSON.stringify({
          event: 'audio_chunk',
          payload: {
            data: base64Data,
            timestamp: Date.now()
          }
        })
      );
    }
  }

  sendVideoFrame(base64Data: string) {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(
        JSON.stringify({
          event: 'video_frame',
          payload: {
            image: base64Data
          }
        })
      );
    }
  }

  sendNextQuestion() {
    if (this.ws?.readyState !== WebSocket.OPEN) {
      console.warn(
        'Cannot request next question: WebSocket is not connected.'
      );
      return;
    }

    this.ws.send(
      JSON.stringify({
        event: 'next_question',
        payload: {}
      })
    );
  }

  sendEnd() {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(
        JSON.stringify({
          event: 'end',
          payload: {}
        })
      );
    }
  }

  disconnect() {
    this.shouldReconnect = false;

    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }

    this.onStatusChange('disconnected');
  }
}
