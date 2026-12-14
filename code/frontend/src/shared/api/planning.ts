import { AuthError } from './auth';
import { request, type SavedProgress } from './learning';

export type SelfLevel = 'unknown' | 'beginner' | 'basic' | 'intermediate';
export interface LearningPreferences {
  version: number;
  goal: string;
  self_reported_level: SelfLevel;
  daily_minutes: number | null;
}
export interface PlanUnit {
  unit_id: string;
  content_version: number;
  title: string;
  goal: string;
  duration_minutes: number;
  prerequisite_ids: string[];
  reason: string;
  completion_rule: string;
  already_completed?: boolean;
}
export interface PlanDay { day_index: number; unit_ids: string[]; total_minutes: number }
export interface PlanExplanation {
  plan_id?: string;
  status: 'ready' | 'fallback';
  source: 'ai' | 'rule';
  summary: string;
  unit_reasons: { unit_id: string; text: string; evidence_ids: string[] }[];
  change_reasons: { change_id: string; text: string }[];
  model: string | null;
  prompt_version: string;
  failure_reason?: 'not_configured' | 'timeout' | 'rate_limited' | 'incomplete_response'
    | 'invalid_response' | 'invalid_generation' | 'provider_unavailable';
}
export interface StudyPlan {
  plan_id: string;
  version: number | null;
  status: 'candidate' | 'accepted' | 'history';
  topic_id: string;
  goal: string;
  daily_minutes: number;
  days: PlanDay[];
  units: PlanUnit[];
  diff: { change_id: string; text: string }[];
  created_at: string;
  accepted_at: string | null;
  policy_label?: string;
  explanation?: PlanExplanation | null;
}
export interface CurrentPlan {
  plan: StudyPlan | null;
  candidate: StudyPlan | null;
  requires_replanning: boolean;
}

export const preferenceApi = {
  get: () => request<LearningPreferences>('preferences'),
  save: (body: Omit<LearningPreferences, 'daily_minutes'> & { daily_minutes: number }) =>
    request<LearningPreferences>('preferences', 'PUT', body),
};
export const planApi = {
  current: () => request<CurrentPlan>('plans/current'),
  get: (id: string) => request<StudyPlan>(`plans/${encodeURIComponent(id)}`),
  propose: (body: {
    request_id: string; topic_id: string; diagnosis_id: string;
    preferences_version: number; base_plan_version: number;
  }) => request<StudyPlan>('plans/proposals', 'POST', body),
  explain: (id: string, request_id: string) =>
    request<PlanExplanation>(`plans/${encodeURIComponent(id)}/explanation`, 'POST', { request_id }),
  accept: (id: string, body: { request_id: string; base_plan_version: number; revision: number }) =>
    request<{ plan: StudyPlan; progress: SavedProgress }>(`plans/${encodeURIComponent(id)}/accept`, 'POST', body),
};
export function newRequestId() {
  return crypto.randomUUID?.() ?? `req-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}
export { AuthError };
