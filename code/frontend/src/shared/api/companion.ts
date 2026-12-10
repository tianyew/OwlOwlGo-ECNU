import { request } from './learning';

export interface AssistantFeedback {
  text: string; level: number; source: 'ai' | 'template'; reason: string;
  model: string | null; prompt_version: string; policy_version: string;
  template_version: string | null; content_kind: string;
  retrieval?: {
    status: 'used' | 'not_used' | 'disabled' | 'empty' | 'filtered' | 'unavailable';
    reason: string | null;
    sources: { chunk_id: string; document_id: string; title: string; source: string;
      license: string; content_version: number; score: number }[];
  };
}
export interface AssistantQuestion {
  id: string; version: number; prompt: string; options: string[]; knowledge_points: string[];
}
export interface PracticeEventBody {
  event_id: string; revision: number; question_id: string;
  action: 'answer' | 'hint' | 'explain' | 'example' | 'scenario' | 'chat' | 'select_question' | 'pause' | 'new_topic';
  selected_index?: number; message?: string;
}
export interface AssistantSession {
  session_id: string; unit_id: string; content_version: number; revision: number;
  status: 'active' | 'paused'; current_question_id: string;
  context_segment?: number;
  questions: AssistantQuestion[]; sample: boolean; source: string;
  lesson: { title: string; goal: string }; updated_at: string;
  question_states: Record<string, { attempt_count: number; wrong_streak: number; hint_level: number;
    last_is_correct: boolean | null; selected_index: number | null; last_feedback: AssistantFeedback | null }>;
  events: (PracticeEventBody & { status: 'pending' | 'succeeded' | 'failed';
    feedback: AssistantFeedback | null; created_at: string; context_segment?: number })[];
  pending_event: string | null; invitation: string | null;
}
export interface EventResult {
  event_id: string; session: AssistantSession; feedback: AssistantFeedback | null; pending: boolean;
}
export interface AssistantPreferences { version: number; proactive_hints: boolean }
export interface MemorySettings {
  version: number; generation: number; enabled: boolean;
  explanation_language: 'zh' | 'en'; show_pinyin: boolean; more_examples: boolean;
}
export interface MemoryList {
  settings: MemorySettings;
  items: { id: string; kind: 'preference' | 'summary'; value?: string | boolean;
    unit_id?: string; question_id?: string; entry_count?: number; valid_until?: string;
    entries?: { event_id: string; user_excerpt: string; assistant_excerpt: string }[] }[];
}
export const companionApi = {
  current: (unitId: string) => request<{ session: AssistantSession | null }>(
    `practice-sessions/current?unit_id=${encodeURIComponent(unitId)}`),
  read: (id: string) => request<AssistantSession>(`practice-sessions/${encodeURIComponent(id)}`),
  start: (requestId: string, unitId: string, version: number) => request<AssistantSession>(
    'practice-sessions', 'POST', { request_id: requestId, unit_id: unitId, content_version: version }),
  event: (id: string, body: PracticeEventBody) => request<EventResult>(
    `practice-sessions/${encodeURIComponent(id)}/events`, 'POST', body),
  preferences: () => request<AssistantPreferences>('intervention-preferences'),
  savePreferences: (body: AssistantPreferences) => request<AssistantPreferences>(
    'intervention-preferences', 'PUT', body),
  memory: () => request<MemoryList>('assistant-memory'),
  saveMemory: ({ generation: _generation, ...body }: MemorySettings) => request<MemorySettings>(
    'assistant-memory/settings', 'PUT', body),
  forgetMemory: (id?: string) => request<MemoryList>(
    id ? `assistant-memory/${encodeURIComponent(id)}` : 'assistant-memory', 'DELETE'),
};
