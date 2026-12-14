import { request } from './learning';

export interface BilingualText { text: string; pinyin: string; translation: string }
export interface LessonContent {
  unit_id: string;
  overview: string;
  vocabulary: { word: string; pinyin: string; meaning: string }[];
  grammar: { explanation: string; examples: BilingualText[] };
  passage: BilingualText;
  dialogue: (BilingualText & { speaker: string })[];
  exercises: { instruction: string; reference_answer: string; explanation: string }[];
  self_check: string[];
}
export interface GeneratedLesson {
  status: 'missing' | 'running' | 'ready' | 'failed';
  unit_id: string;
  title: string;
  goal: string;
  plan_id: string;
  lesson_id: string | null;
  content: LessonContent | null;
  model: string | null;
  generated_at: string | null;
  prompt_version: string;
  failure_code: string | null;
}
export const lessonApi = {
  get: (unitId: string, planId: string) => request<GeneratedLesson>(
    `lessons/${encodeURIComponent(unitId)}?plan_id=${encodeURIComponent(planId)}`,
  ),
  generate: (unitId: string, planId: string, requestId: string) => request<GeneratedLesson>(
    `lessons/${encodeURIComponent(unitId)}/generate`, 'POST', { plan_id: planId, request_id: requestId },
  ),
};
