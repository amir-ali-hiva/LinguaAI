/** Shared TypeScript contracts aligned with FastAPI schemas. */

export interface SpeechSegment {
  lang: 'fa' | 'en';
  text: string;
  audio_url?: string | null;
}

export interface DetectedError {
  category: 'grammar' | 'vocabulary' | 'sentence_structure' | 'pronunciation';
  pattern_key: string;
  incorrect_span: string;
  correct_form: string;
  explanation_fa: string;
  is_current_objective: boolean;
}

export interface StructuredTurnEvidence {
  transcript: string;
  audio_quality: 'clear' | 'noisy' | 'unintelligible' | 'text';
  is_correct: boolean | null;
  objective_step_completed: boolean;
  pronunciation_note_fa?: string | null;
  detected_errors: DetectedError[];
  vocab_practiced: string[];
  off_topic_turn: boolean;
}

export interface Learner {
  id: number;
  username: string;
  display_name: string;
  l1_code: string;
  l2_code: string;
  scaffolding_level: 'high' | 'medium' | 'low';
  calibrated: boolean;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  learner: Learner;
}

export interface LessonSummary {
  id: number;
  lesson_code: string;
  order_index: number;
  title: string;
  objective: string;
  status: 'locked' | 'unlocked' | 'in_progress' | 'completed';
  current_phase: string;
  micro_step_index: number;
  cold_recall_score: number | null;
  lesson_slice: {
    pages?: string;
    vocabulary?: Array<{ en: string; fa: string }>;
    grammar_focus?: { title?: string; rules?: string[] };
    sample_dialogues?: string[];
  };
}

export interface UnitOverview {
  id: number;
  unit_number: number;
  title: string;
  objectives: string[];
  lessons: LessonSummary[];
}

export interface CurriculumOverview {
  book_slug: string;
  book_title: string;
  cefr_level: string;
  units: UnitOverview[];
  due_reviews_count: number;
  active_mistakes_count: number;
}

export interface SessionTurn {
  id: number;
  role: 'learner' | 'tutor';
  input_mode: 'text' | 'audio';
  transcript_text: string;
  speech_segments?: SpeechSegment[] | null;
  turn_evidence?: StructuredTurnEvidence | null;
  created_at: string;
}

export interface SessionState {
  id: number;
  lesson_code: string;
  lesson_title: string;
  mode: string;
  current_phase: string;
  micro_step_index: number;
  lesson_status: string;
  turns: SessionTurn[];
}

export interface TurnResponse {
  session_id: number;
  learner_transcript: string;
  audio_quality: string;
  tutor_reply: string;
  speech_segments: SpeechSegment[];
  evidence: StructuredTurnEvidence;
  current_phase: string;
  micro_step_index: number;
  lesson_status: string;
  escalated_mistake?: string | null;
  ready_for_cold_recall: boolean;
  model_used: string;
  latency_ms: number;
}

export interface ColdRecallItem {
  id: string;
  prompt_fa: string;
  item_type: string;
}

export interface AssessmentStart {
  lesson_code: string;
  lesson_title: string;
  items: ColdRecallItem[];
}

export interface AssessmentResult {
  lesson_code: string;
  score: number;
  passed: boolean;
  unlocked_next_lesson_code?: string | null;
  feedback_summary_fa: string;
  item_results: Array<{
    item_id: string;
    is_correct: boolean;
    user_answer: string;
    expected_example: string;
    feedback_fa: string;
  }>;
}

export interface MistakeItem {
  id: number;
  error_category: string;
  pattern_key: string;
  example_incorrect: string;
  example_correct: string;
  explanation_fa: string;
  occurrence_count: number;
  status: 'active' | 'escalated' | 'resolved' | 'dismissed';
  interval_days: number;
}
