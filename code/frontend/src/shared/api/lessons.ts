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
  retrieval?: {
    status: 'matched' | 'empty' | 'disabled' | 'unavailable'; difficulty: number;
    sources: { title: string; document_id: string; chunk_id: string; version: number; page: string }[];
  } | null;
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
  archive: (id: string) => request<GeneratedLesson>(`lessons/archive/${encodeURIComponent(id)}`),
  preview: (unitId: string, planId: string, lessonId: string, requestId: string) =>
    request<GeneratedLesson>(`lessons/${encodeURIComponent(unitId)}/generate`, 'POST',
      { plan_id: planId, request_id: requestId, replace_lesson_id: lessonId }),
  select: (unitId: string, planId: string, version: number, currentId: string, lessonId: string) =>
    request<GeneratedLesson>(`lessons/${encodeURIComponent(unitId)}/selection`, 'PUT',
      { plan_id: planId, version, current_lesson_id: currentId, lesson_id: lessonId }),
  get: (unitId: string, planId: string) => request<GeneratedLesson>(
    `lessons/${encodeURIComponent(unitId)}?plan_id=${encodeURIComponent(planId)}`,
  ),
  generate: (unitId: string, planId: string, requestId: string) => request<GeneratedLesson>(
    `lessons/${encodeURIComponent(unitId)}/generate`, 'POST', { plan_id: planId, request_id: requestId },
  ),
};
