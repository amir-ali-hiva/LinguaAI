/** REST API client communicating exclusively with the LinguaAI FastAPI backend. */

import type {
  AssessmentResult,
  AssessmentStart,
  AuthResponse,
  CurriculumOverview,
  MistakeItem,
  SessionState,
  TurnResponse,
} from '@/types/api';

let baseUrl = process.env.EXPO_PUBLIC_API_URL || 'http://127.0.0.1:8000';
let authToken: string | null = null;

export function setApiBaseUrl(url: string): void {
  baseUrl = url.replace(/\/+$/, '');
}

export function getApiBaseUrl(): string {
  return baseUrl;
}

export function setAuthToken(token: string | null): void {
  authToken = token;
}

async function requestJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    ...(init.headers as Record<string, string> | undefined),
  };
  if (authToken) {
    headers.Authorization = `Bearer ${authToken}`;
  }
  if (!(init.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }

  const res = await fetch(`${baseUrl}${path}`, { ...init, headers });
  if (!res.ok) {
    const errText = await res.text();
    throw new Error(`API ${res.status}: ${errText}`);
  }
  return (await res.json()) as T;
}

export const apiClient = {
  register(username: string, displayName: string, password: string): Promise<AuthResponse> {
    return requestJson<AuthResponse>('/auth/register', {
      method: 'POST',
      body: JSON.stringify({ username, display_name: displayName, password }),
    });
  },

  login(username: string, password: string): Promise<AuthResponse> {
    return requestJson<AuthResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    });
  },

  submitCalibration(
    familiarity: 'absolute_beginner' | 'knows_basics' | 'reviewed_unit1',
    answers: Array<{ question_id: string; answer: string }>
  ) {
    return requestJson<{
      recommended_lesson_code: string;
      scaffolding_level: 'high' | 'medium' | 'low';
      score: number;
      explanation_fa: string;
    }>('/calibration/submit', {
      method: 'POST',
      body: JSON.stringify({ familiarity_self_rating: familiarity, answers }),
    });
  },

  getCurriculum(): Promise<CurriculumOverview> {
    return requestJson<CurriculumOverview>('/curriculum');
  },

  createSession(
    lessonCode: string,
    mode: 'teaching' | 'free_practice' | 'spaced_review' = 'teaching'
  ): Promise<SessionState> {
    return requestJson<SessionState>('/sessions', {
      method: 'POST',
      body: JSON.stringify({ lesson_code: lessonCode, mode }),
    });
  },

  sendTextTurn(
    sessionId: number,
    text: string,
    requestedPersianHelp = false
  ): Promise<TurnResponse> {
    return requestJson<TurnResponse>(`/sessions/${sessionId}/turns`, {
      method: 'POST',
      body: JSON.stringify({ text, requested_persian_help: requestedPersianHelp }),
    });
  },

  sendAudioTurn(
    sessionId: number,
    audioUri: string,
    durationSeconds: number,
    mimeType = 'audio/m4a'
  ): Promise<TurnResponse> {
    const formData = new FormData();
    formData.append('duration_seconds', String(durationSeconds));
    formData.append('audio', {
      uri: audioUri,
      name: 'ptt_turn.m4a',
      type: mimeType,
    } as unknown as Blob);

    return requestJson<TurnResponse>(`/sessions/${sessionId}/turns`, {
      method: 'POST',
      body: formData,
    });
  },

  endSession(sessionId: number): Promise<{ session_id: number; summary_text: string }> {
    return requestJson(`/sessions/${sessionId}/end`, { method: 'POST' });
  },

  getAssessment(lessonCode: string, kind: 'cold-recall' | 'challenge'): Promise<AssessmentStart> {
    return requestJson<AssessmentStart>(`/assessments/${lessonCode}/${kind}`);
  },

  submitAssessment(
    lessonCode: string,
    kind: 'cold-recall' | 'challenge',
    answers: Array<{ item_id: string; answer: string }>
  ): Promise<AssessmentResult> {
    return requestJson<AssessmentResult>(`/assessments/${lessonCode}/${kind}`, {
      method: 'POST',
      body: JSON.stringify({ answers }),
    });
  },

  getUnitAssessment(unitNumber: number): Promise<AssessmentStart> {
    return requestJson<AssessmentStart>(`/assessments/unit/${unitNumber}`);
  },

  submitUnitAssessment(
    unitNumber: number,
    answers: Array<{ item_id: string; answer: string }>
  ): Promise<AssessmentResult> {
    return requestJson<AssessmentResult>(`/assessments/unit/${unitNumber}`, {
      method: 'POST',
      body: JSON.stringify({ answers }),
    });
  },

  listMistakes(): Promise<MistakeItem[]> {
    return requestJson<MistakeItem[]>('/memory/mistakes');
  },

  updateMistakeStatus(
    mistakeId: number,
    status: 'active' | 'resolved' | 'dismissed'
  ): Promise<MistakeItem> {
    return requestJson<MistakeItem>(`/memory/mistakes/${mistakeId}`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    });
  },
};
