import { AuthError } from './auth';
import { request, type SavedProgress, type StudyFocus } from './learning';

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
  study_focus?: StudyFocus;
  plan_id: string;
  edition?: number;
  last_unit_id?: string;
  self_reported_level?: SelfLevel;
  inherited_lessons?: Record<string, string>;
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
export interface CourseEdition {
  plan_id: string; topic_id: string; version: number; edition: number;
  active: boolean; compatible: boolean; accepted_at: string;
  goal: string; daily_minutes: number; self_reported_level: SelfLevel;
  last_unit_id: string | null;
  units: {
    unit_id: string; title: string; lesson_id: string | null;
    unlinked_results?: boolean;
    versions: { lesson_id: string; generated_at: string; last_score?: number | null }[];
  }[];
}
interface SwitchRequest {
  request_id: string; base_plan_version: number; revision: number; confirm_switch: boolean;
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
  library: () => request<CourseEdition[]>('plans/library'),
  position: (planId: string, version: number, unit_id: string) =>
    request(`plans/${encodeURIComponent(planId)}/position`, 'PUT', { version, unit_id }),
  restore: (id: string, body: SwitchRequest) =>
    request<{ plan: StudyPlan; progress: SavedProgress }>(`plans/${encodeURIComponent(id)}/restore`, 'POST', body),
  current: () => request<CurrentPlan>('plans/current'),
  get: (id: string) => request<StudyPlan>(`plans/${encodeURIComponent(id)}`),
  propose: (body: {
    request_id: string; topic_id: string; diagnosis_id: string;
    preferences_version: number; base_plan_version: number;
  }) => request<StudyPlan>('plans/proposals', 'POST', body),
  explain: (id: string, request_id: string) =>
    request<PlanExplanation>(`plans/${encodeURIComponent(id)}/explanation`, 'POST', { request_id }),
  accept: (id: string, body: SwitchRequest) =>
    request<{ plan: StudyPlan; progress: SavedProgress }>(`plans/${encodeURIComponent(id)}/accept`, 'POST', body),
};
export function newRequestId() {
  return crypto.randomUUID?.() ?? `req-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}
export { AuthError };
